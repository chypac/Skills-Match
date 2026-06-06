"""
Шаг 3: семантический матчинг навыков рынка с навыками учебных программ.

Входы:
  curriculum_db.json       — учебные программы (37 направлений)
  market_skills_by_okz.json — навыки рынка по 2-значным ОКЗ

Логика:
  1. Собираем все уникальные навыки (рынок + программы) -> embed через FRIDA.
     Эмбеддинги кэшируются на диск, чтобы не пересчитывать.
  2. Для каждой пары (программа, ОКЗ-код, который есть и у программы и на рынке):
     - матрица cosine similarity [навыки_рынка × навыки_программы]
     - missing  = навыки рынка без хорошего матча в программе
     - extra    = навыки программы без хорошего матча на рынке
     - matches  = пары с sim ≥ THRESHOLD
     - метрики: coverage_market, relevance_curriculum, Jaccard
  3. Сохраняем match_results.json.

Запуск:
    python analysis\\match_curriculum_to_market.py
    python analysis\\match_curriculum_to_market.py --threshold 0.65
    python analysis\\match_curriculum_to_market.py --top-market 50  # огранич. рынка
    python analysis\\match_curriculum_to_market.py --min-freq 3     # фильтр шума
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import argparse
import json
import pickle
import threading
import time
from typing import Iterable

import numpy as np
import requests
from tqdm import tqdm

import config


# ---------------------------------------------------------------------
# КЭШ ЭМБЕДДИНГОВ
# ---------------------------------------------------------------------
class EmbeddingCache:
    """Кэш эмбеддингов в pickle (float32 binary), с асинхронным сохранением.
    Pickle в 50x быстрее JSON для словарей np.ndarray.
    save_async() запускает запись в фоновом потоке - основной поток не блокируется.
    """

    def __init__(self, json_path: Path):
        self.json_path = json_path                    # старый формат (для миграции)
        self.path = json_path.with_suffix('.pkl')     # новый формат (основной)
        self.data: dict[str, np.ndarray] = {}
        self._save_thread: threading.Thread | None = None
        self._save_lock = threading.Lock()

        # 1. Если уже есть .pkl - грузим его.
        if self.path.exists():
            with open(self.path, 'rb') as f:
                self.data = pickle.load(f)
            print(f"  📦 Загружен кэш .pkl: {len(self.data):,} эмбеддингов")
            return

        # 2. Иначе - проверяем старый JSON и мигрируем.
        if json_path.exists():
            print(f"  ⚙️  Миграция JSON → PKL...")
            with open(json_path, encoding='utf-8') as f:
                old = json.load(f)
            self.data = {k: np.asarray(v, dtype=np.float32) for k, v in old.items()}
            self.save()  # синхронно для первой миграции
            print(f"  ✅ Мигрировано {len(self.data):,} эмбеддингов в {self.path.name}")

    def get(self, text: str) -> np.ndarray | None:
        return self.data.get(text)

    def set(self, text: str, vec: np.ndarray):
        # Принудительно float32 для компактности.
        self.data[text] = vec.astype(np.float32, copy=False)

    def _save_blocking(self, snapshot: dict[str, np.ndarray]):
        """Внутренний метод - блокирующая запись."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.tmp.pkl')
        with open(tmp, 'wb') as f:
            pickle.dump(snapshot, f, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(self.path)

    def save(self):
        """Синхронное сохранение (только для финального save и миграции)."""
        with self._save_lock:
            self._save_blocking(dict(self.data))

    def save_async(self):
        """Запускает запись в фоновом потоке. Если предыдущий save ещё идёт - пропускаем."""
        # Если поток ещё работает - не запускаем новый, прошлый закончит свежие данные.
        if self._save_thread is not None and self._save_thread.is_alive():
            return
        # Делаем снапшот dict-а - чтобы основной поток мог дальше менять self.data
        # без race condition.
        snapshot = dict(self.data)

        def _worker():
            with self._save_lock:
                try:
                    self._save_blocking(snapshot)
                except Exception as e:
                    print(f"  ⚠️  async save fail: {e}")

        self._save_thread = threading.Thread(target=_worker, daemon=True)
        self._save_thread.start()

    def wait_for_save(self):
        """Дождаться завершения фонового сохранения."""
        if self._save_thread is not None and self._save_thread.is_alive():
            self._save_thread.join()


# ---------------------------------------------------------------------
# ЗАПРОС ЭМБЕДДИНГА У OLLAMA
# ---------------------------------------------------------------------
def _normalize(vec: np.ndarray) -> np.ndarray:
    """L2-нормализация для cosine similarity через dot product."""
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


def embed_one(text: str, model: str, url: str, prefix: str = "") -> np.ndarray:
    """Эмбеддинг одного текста.
    Сначала пробует новый /api/embed, при 404 - старый /api/embeddings.
    Префикс (если есть) добавляется к тексту (для моделей типа FRIDA с task-prefix).
    """
    input_text = f"{prefix}{text}" if prefix else text

    # 1. Новый эндпоинт (Ollama >= 0.1.30).
    try:
        resp = requests.post(
            url,
            json={"model": model, "input": input_text},
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        if 'embeddings' in data and data['embeddings']:
            vec = np.asarray(data['embeddings'][0], dtype=np.float32)
        elif 'embedding' in data:
            vec = np.asarray(data['embedding'], dtype=np.float32)
        else:
            raise RuntimeError(f"Пустой ответ /api/embed: {list(data.keys())}")
    except requests.HTTPError as e:
        # 2. Fallback на старый эндпоинт /api/embeddings (для моделей
        # без capability=embedding, типа evilfreelancer/FRIDA).
        if e.response is not None and e.response.status_code == 404:
            legacy_url = url.rsplit('/', 1)[0] + '/embeddings'
            resp = requests.post(
                legacy_url,
                json={"model": model, "prompt": input_text},
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            vec = np.asarray(data['embedding'], dtype=np.float32)
        else:
            raise

    return _normalize(vec)


def embed_many(
    texts: list[str], model: str, url: str, prefix: str = "", timeout: int = 90
) -> list[np.ndarray]:
    """Эмбеддит пачку текстов одним запросом /api/embed.
    Ollama поддерживает массив в input - в десятки раз быстрее, чем по одному.
    Возвращает список нормализованных векторов в том же порядке.
    """
    inputs = [f"{prefix}{t}" if prefix else t for t in texts]
    resp = requests.post(
        url,
        json={"model": model, "input": inputs},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    embs = data.get('embeddings') or []
    if len(embs) != len(texts):
        raise RuntimeError(
            f"Ollama вернул {len(embs)} эмбеддингов на {len(texts)} текстов"
        )
    return [_normalize(np.asarray(e, dtype=np.float32)) for e in embs]


def _embed_with_binary_split(
    chunk: list[str],
    cache: EmbeddingCache,
    result: dict,
    embed_many_fn,
    embed_one_fn,
    pbar,
) -> tuple[int, list[str]]:
    """Бинарный поиск проблемного текста.

    Делит чанк пополам и пробует каждую половину. На рекурсии находит
    конкретные тексты, валящие бэкенд (которые возвращают ошибку),
    пропускает их и эмбеддит остальные.

    Возвращает: (количество_успешных, список_проблемных_текстов)
    """
    if not chunk:
        return 0, []

    # Если 1 элемент - пробуем поодиночке. Если опять падает - это ядовитый текст.
    if len(chunk) == 1:
        try:
            vec = embed_one_fn(chunk[0])
            cache.set(chunk[0], vec)
            result[chunk[0]] = vec
            pbar.update(1)
            return 1, []
        except Exception:
            pbar.update(1)
            return 0, [chunk[0]]

    # Иначе - пробуем как батч.
    try:
        vecs = embed_many_fn(chunk)
        for text, vec in zip(chunk, vecs):
            cache.set(text, vec)
            result[text] = vec
        pbar.update(len(chunk))
        return len(chunk), []
    except Exception:
        # Делим пополам и рекурсивно.
        mid = len(chunk) // 2
        ok1, bad1 = _embed_with_binary_split(chunk[:mid], cache, result, embed_many_fn, embed_one_fn, pbar)
        ok2, bad2 = _embed_with_binary_split(chunk[mid:], cache, result, embed_many_fn, embed_one_fn, pbar)
        return ok1 + ok2, bad1 + bad2


def embed_batch(
    texts: Iterable[str],
    cache: EmbeddingCache,
    embed_many_fn,
    embed_one_fn,
    batch_size: int = 128,
    progress_log: Path | None = None,
    label: str = "эмбеддер",
) -> dict[str, np.ndarray]:
    """Возвращает {text: vector}. Использует кэш, async-save и батч-эндпоинт бэкенда.
    embed_many_fn(list[str])->list[vec] и embed_one_fn(str)->vec задаёт вызывающий код
    (Ollama/FRIDA или GigaChat) — сама функция от конкретного бэкенда не зависит."""
    texts = list(set(t for t in texts if t))  # уникальные, не пустые
    result = {}
    to_compute = []

    for t in texts:
        cached = cache.get(t)
        if cached is not None:
            result[t] = cached
        else:
            to_compute.append(t)

    if not to_compute:
        print(f"  📦 Все {len(texts)} навыков из кэша.")
        return result

    print(f"  📦 Из кэша: {len(texts) - len(to_compute):,}, новых: {len(to_compute):,}, "
          f"batch={batch_size}")

    # Лог-файл с прогрессом (на случай если tqdm не виден в фоне).
    def log(msg: str):
        if progress_log:
            with open(progress_log, 'a', encoding='utf-8') as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        # Также в stdout (через tqdm.write чтобы не ломать progress bar).
        pbar.write(msg) if 'pbar' in locals() else print(msg)

    # Делим на чанки по batch_size.
    chunks = [to_compute[i:i + batch_size] for i in range(0, len(to_compute), batch_size)]
    consecutive_chunk_fails = 0
    save_every_chunks = 10

    if progress_log:
        with open(progress_log, 'w', encoding='utf-8') as f:
            f.write(f"=== start: {len(to_compute):,} новых, batch={batch_size}, "
                    f"чанков={len(chunks)} ===\n")

    pbar = tqdm(total=len(to_compute), desc="  embed", unit="нав")
    t_start = time.time()
    for ci, chunk in enumerate(chunks):
        t_chunk = time.time()
        try:
            vecs = embed_many_fn(chunk)
            for text, vec in zip(chunk, vecs):
                cache.set(text, vec)
                result[text] = vec
            consecutive_chunk_fails = 0
            pbar.update(len(chunk))
        except Exception as e:
            # Логируем явно в файл + stderr (tqdm.write может затеряться).
            err_msg = (f"  ⚠️  Чанк {ci+1}/{len(chunks)} ({len(chunk)} нав) ПРОВАЛ: "
                       f"{type(e).__name__}: {str(e)[:150]}")
            pbar.write(err_msg)
            print(err_msg, file=sys.stderr, flush=True)
            if progress_log:
                with open(progress_log, 'a', encoding='utf-8') as f:
                    f.write(f"[{time.strftime('%H:%M:%S')}] {err_msg}\n")
            # Бинарный поиск проблемного текста: рекурсивно делим пополам.
            ok, bad = _embed_with_binary_split(chunk, cache, result, embed_many_fn, embed_one_fn, pbar)
            if bad:
                bad_msg = f"     🚫 Пропущено как ядовитые тексты ({len(bad)} шт.): " + \
                          ", ".join(f"'{t[:30]}...'" for t in bad[:3])
                pbar.write(bad_msg)
                print(bad_msg, file=sys.stderr, flush=True)
            if ok == 0 and not bad:
                consecutive_chunk_fails += 1
                if consecutive_chunk_fails >= 3:
                    pbar.close()
                    cache.save()
                    raise RuntimeError(
                        f"3 чанка подряд провалились без всякого успеха. "
                        f"Бэкенд '{label}' не работает. Кэш в {cache.path}."
                    ) from e
            else:
                consecutive_chunk_fails = 0

        dt = time.time() - t_chunk
        # Логируем каждый чанк в файл - чтобы видеть прогресс даже без tqdm.
        if progress_log:
            done = (ci + 1) * batch_size
            elapsed = time.time() - t_start
            rate = (done / elapsed) if elapsed > 0 else 0
            eta_min = (len(to_compute) - done) / rate / 60 if rate > 0 else 0
            with open(progress_log, 'a', encoding='utf-8') as f:
                f.write(f"[{time.strftime('%H:%M:%S')}] chunk {ci+1}/{len(chunks)}: "
                        f"{dt:.1f}s, всего {len(cache.data):,} в кэше, "
                        f"скорость {rate:.1f} нав/с, ETA {eta_min:.1f} мин\n")

        # Async save - не блокирует основной поток.
        if (ci + 1) % save_every_chunks == 0:
            cache.save_async()

    pbar.close()
    # Финальный синхронный save - чтобы 100% записалось перед выходом.
    cache.wait_for_save()
    cache.save()
    return result


# ---------------------------------------------------------------------
# МАТЧИНГ НАВЫКОВ
# ---------------------------------------------------------------------
def match_skills(
    market_skills: list[tuple[str, int]],   # [(skill, freq)]
    curr_skills: list[tuple[str, int]],
    embeddings: dict[str, np.ndarray],
    threshold: float,
) -> dict:
    """Строит матрицу сходства и возвращает метрики/списки."""
    # Векторы (только те, что удалось эмбеддить).
    market_filtered = [(s, f) for s, f in market_skills if s in embeddings]
    curr_filtered = [(s, f) for s, f in curr_skills if s in embeddings]

    if not market_filtered or not curr_filtered:
        return {
            'n_market': len(market_filtered),
            'n_curriculum': len(curr_filtered),
            'matches': [],
            'missing': [{'skill': s, 'freq': f} for s, f in market_filtered],
            'extra': [{'skill': s, 'weight': f} for s, f in curr_filtered],
            'metrics': {
                'coverage_market': 0.0,
                'relevance_curriculum': 0.0,
                'jaccard': 0.0,
            },
        }

    M = np.stack([embeddings[s] for s, _ in market_filtered])  # [n_m, dim]
    C = np.stack([embeddings[s] for s, _ in curr_filtered])    # [n_c, dim]

    # Косинус — векторы уже нормализованы, поэтому dot product.
    sim = M @ C.T  # [n_m, n_c]

    # Для каждого рыночного навыка: лучший матч в программе
    market_max = sim.max(axis=1)
    market_argmax = sim.argmax(axis=1)

    # Для каждого программного: лучший матч на рынке
    curr_max = sim.max(axis=0)

    # Совпадения: рыночный навык, который НАШЁЛ матч
    matches = []
    for i, (m_skill, m_freq) in enumerate(market_filtered):
        if market_max[i] >= threshold:
            j = int(market_argmax[i])
            c_skill = curr_filtered[j][0]
            matches.append({
                'market_skill': m_skill,
                'market_freq': m_freq,
                'curriculum_skill': c_skill,
                'similarity': round(float(market_max[i]), 3),
            })

    # Пропуски (дефицит): рыночные навыки без хорошего матча
    missing = [
        {'skill': s, 'freq': f, 'best_sim': round(float(market_max[i]), 3)}
        for i, (s, f) in enumerate(market_filtered) if market_max[i] < threshold
    ]
    missing.sort(key=lambda x: -x['freq'])

    # Избытки: программные навыки без хорошего матча на рынке
    extra = [
        {'skill': s, 'weight': f, 'best_sim': round(float(curr_max[i]), 3)}
        for i, (s, f) in enumerate(curr_filtered) if curr_max[i] < threshold
    ]
    extra.sort(key=lambda x: -x['weight'])

    n_match_unique = len(matches)
    coverage_market = n_match_unique / len(market_filtered) if market_filtered else 0
    relevance_curriculum = (
        sum(1 for s in curr_max if s >= threshold) / len(curr_filtered)
        if curr_filtered else 0
    )
    union = len(market_filtered) + len(curr_filtered) - n_match_unique
    jaccard = n_match_unique / union if union else 0

    return {
        'n_market': len(market_filtered),
        'n_curriculum': len(curr_filtered),
        'matches': sorted(matches, key=lambda x: -x['similarity']),
        'missing': missing,
        'extra': extra,
        'metrics': {
            'coverage_market': round(coverage_market, 3),
            'relevance_curriculum': round(relevance_curriculum, 3),
            'jaccard': round(jaccard, 3),
        },
    }


# ---------------------------------------------------------------------
# ГЛАВНОЕ
# ---------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--threshold', type=float, default=0.6,
                        help='Порог cosine similarity для совпадения (по умолч. 0.6 для FRIDA)')
    parser.add_argument('--top-market', type=int, default=100,
                        help='Топ-N навыков рынка на ОКЗ (по умолч. 100)')
    parser.add_argument('--min-freq', type=int, default=3,
                        help='Мин. частота навыка на рынке (по умолч. 3 - убирает шум)')
    parser.add_argument('--model', type=str, default=None,
                        help='Override модель эмбеддингов')
    parser.add_argument('--prefix', type=str, default=None,
                        help='Override task-prefix (например "paraphrase: " для FRIDA)')
    parser.add_argument('--batch-size', type=int, default=128,
                        help='Размер батча для эмбеддингов (по умолч. 128). Больше = быстрее, но нужно больше VRAM.')
    parser.add_argument('--backend', choices=['ollama', 'gigachat'], default='ollama',
                        help='Бэкенд эмбеддингов: ollama (FRIDA, локально — дефолт) '
                             'или gigachat (GigaChat Embeddings, облако Сбера; нужен .env с GIGACHAT_API_KEY).')
    args = parser.parse_args()

    backend = args.backend
    if backend == 'gigachat':
        # Облачный бэкенд Сбера. Импорт локальный, чтобы ollama-путь не зависел от него.
        from gigachat_embeddings import GigaChatEmbedder
        embedder = GigaChatEmbedder(model=config.GIGACHAT_EMBED_MODEL)
        embed_many_fn = embedder.embed_many
        embed_one_fn = lambda t: embedder.embed_many([t])[0]
        cache_path = Path(config.EMBEDDINGS_CACHE_GIGACHAT_JSON)
        label = f"GigaChat:{config.GIGACHAT_EMBED_MODEL}"
        batch_size = min(args.batch_size, 64)  # у облачного API скромнее лимит на батч
    else:
        model = args.model or config.EMBEDDING_MODEL
        prefix = args.prefix if args.prefix is not None else config.EMBEDDING_PREFIX
        url = config.OLLAMA_EMBED_URL
        embed_many_fn = lambda ts: embed_many(ts, model, url, prefix=prefix)
        embed_one_fn = lambda t: embed_one(t, model, url, prefix=prefix)
        cache_path = Path(config.EMBEDDINGS_CACHE_JSON)
        label = model
        batch_size = args.batch_size

    print("=" * 70)
    print("🧠 СЕМАНТИЧЕСКИЙ МАТЧИНГ ПРОГРАММ И РЫНКА")
    print("=" * 70)
    print(f"Бэкенд эмбеддингов: {backend}  ({label})")
    print(f"Порог сходства:     {args.threshold}")
    print(f"Топ-N рынка на ОКЗ: {args.top_market}")
    print(f"Мин. частота:       {args.min_freq}")
    print()

    # 1. Проверка доступности бэкенда
    if backend == 'ollama':
        try:
            r = requests.get(config.OLLAMA_BASE_URL + "/", timeout=5)
            if r.status_code != 200:
                print(f"⚠️  Ollama ответил {r.status_code}")
        except Exception as e:
            print(f"❌ Ollama недоступен: {e}")
            print(f"   Запусти: ollama serve")
            print(f"   И:        ollama pull {label}")
            sys.exit(1)
    else:
        print("☁️  Бэкенд GigaChat: эмбеддинги считаются через облачный API Сбера")
        print("    (нужен GIGACHAT_API_KEY в .env; это сетевые запросы, не локально).")
        print()

    # 2. Загрузка данных
    with open(config.CURRICULUM_DB_JSON, encoding='utf-8') as f:
        curriculum = json.load(f)
    with open(config.MARKET_SKILLS_BY_OKZ_JSON, encoding='utf-8') as f:
        market = json.load(f)
    print(f"📚 Программ: {len(curriculum)},  ОКЗ на рынке: {len(market)}")

    # 3. Сборка всех уникальных навыков
    all_skills: set[str] = set()
    for p in curriculum.values():
        all_skills.update(p.get('all_hard_skills', []))
        all_skills.update(p.get('all_soft_skills', []))
    for okz, bucket in market.items():
        # Берём только частые (отбрасываем шум).
        for s, f in bucket.get('hard_skills', {}).items():
            if f >= args.min_freq:
                all_skills.add(s)
        for s, f in bucket.get('soft_skills', {}).items():
            if f >= args.min_freq:
                all_skills.add(s)

    print(f"🔤 Уникальных навыков (всего): {len(all_skills):,}")
    print()

    # 4. Эмбеддинги (с кэшем; кэш отдельный под каждый бэкенд)
    cache = EmbeddingCache(cache_path)
    print("🧮 Считаю эмбеддинги...")
    t0 = time.time()
    progress_log = Path(config.DATA_DIR) / "data" / "embed_progress.log"
    print(f"   Лог прогресса: {progress_log}")
    embeddings = embed_batch(
        all_skills, cache, embed_many_fn, embed_one_fn,
        batch_size=batch_size, progress_log=progress_log, label=label,
    )
    elapsed = time.time() - t0
    print(f"   Готово за {elapsed:.1f}s, кэш: {len(cache.data):,} навыков")
    print()

    # 5. Матчинг для каждой пары (программа, ОКЗ)
    results = {}
    pbar = tqdm(curriculum.items(), desc="Матчинг программ", unit="прогр")
    for prog_id, prog in pbar:
        curr_hard_freq = prog.get('hard_skills_freq', {})
        curr_soft_freq = prog.get('soft_skills_freq', {})
        curr_hard = sorted(curr_hard_freq.items(), key=lambda x: -x[1])
        curr_soft = sorted(curr_soft_freq.items(), key=lambda x: -x[1])

        prog_results = {
            'direction': prog['direction'],
            'okz_codes': prog['okz_codes_2digit'],
            'per_okz': {},
        }

        for okz in prog['okz_codes_2digit']:
            if okz not in market:
                continue  # этот ОКЗ есть в программе, но нет ни одной вакансии (или отфильтровались все)

            market_bucket = market[okz]

            # Топ-N hard и soft с фильтром по частоте.
            market_hard_all = [
                (s, f) for s, f in market_bucket['hard_skills'].items()
                if f >= args.min_freq
            ]
            market_hard = sorted(market_hard_all, key=lambda x: -x[1])[:args.top_market]

            market_soft_all = [
                (s, f) for s, f in market_bucket['soft_skills'].items()
                if f >= args.min_freq
            ]
            market_soft = sorted(market_soft_all, key=lambda x: -x[1])[:args.top_market]

            hard_match = match_skills(market_hard, curr_hard, embeddings, args.threshold)
            soft_match = match_skills(market_soft, curr_soft, embeddings, args.threshold)

            prog_results['per_okz'][okz] = {
                'n_vacancies': market_bucket['n_vacancies'],
                'hard': hard_match,
                'soft': soft_match,
            }

        results[prog_id] = prog_results

    pbar.close()

    # 6. Сохранение
    out_path = Path(config.MATCH_RESULTS_JSON)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # 7. Статистика
    print()
    print("=" * 70)
    print("📊 СВОДКА ПО МАТЧИНГУ")
    print("=" * 70)

    rows = []
    for prog_id, p in results.items():
        for okz, r in p['per_okz'].items():
            rows.append({
                'prog': prog_id,
                'direction': p['direction'][:40],
                'okz': okz,
                'cov_h': r['hard']['metrics']['coverage_market'],
                'rel_h': r['hard']['metrics']['relevance_curriculum'],
                'jac_h': r['hard']['metrics']['jaccard'],
                'n_v': r['n_vacancies'],
            })

    rows.sort(key=lambda x: -x['n_v'])
    print(f"{'Программа':<42}{'ОКЗ':>5}{'Вак-й':>8}{'CovM':>7}{'RelP':>7}{'Jacc':>7}")
    print("-" * 76)
    for r in rows[:25]:
        print(f"{r['direction']:<42}{r['okz']:>5}{r['n_v']:>8}"
              f"{r['cov_h']:>7.2f}{r['rel_h']:>7.2f}{r['jac_h']:>7.2f}")

    print()
    print(f"📁 {out_path}")
    print(f"📁 {cache_path} (кэш на {len(cache.data):,} навыков)")


if __name__ == '__main__':
    main()
