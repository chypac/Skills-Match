"""
GigaChat Embeddings (Сбер) — альтернативный бэкенд эмбеддингов для матчинга.

ЗАЧЕМ
-----
Преподаватель спросил: «почему FRIDA, а не ГигаЭмбеддинг от Сбера?».
Важно: FRIDA — это ТОЖЕ модель Сбера (команда ai-forever / SberDevices), лидер
бенчмарка ruMTEB для русского языка, и она работает локально и бесплатно. Поэтому
FRIDA остаётся дефолтным бэкендом. Этот модуль добавляет GigaChat Embeddings как
второй, облачный (API) бэкенд от Сбера — чтобы можно было пересчитать матчинг на нём
и сравнить.

Документация: https://developers.sber.ru/docs/ru/gigachat/api/embeddings

КЛЮЧ
----
Нужен Authorization key из личного кабинета GigaChat (https://developers.sber.ru/studio).
Положи его в файл .env в корне проекта:
    GIGACHAT_API_KEY=<твой Authorization key>

СМОУК-ТЕСТ (проверить, что ключ работает и эмбеддинги осмысленные):
    python analysis\\gigachat_embeddings.py "Python" "программирование" "повар"
Ожидаем: 'Python' и 'программирование' близки, 'повар' — далеко.
"""
import os
import sys
import time
import uuid

import numpy as np
import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Сбер использует «Минцифры/Russian Trusted» CA — стандартный requests ругается на
# сертификат. verify=False + глушим предупреждение (так же сделано в
# src/gigachat_integration.py). Для продакшена корректнее установить корневой
# сертификат Минцифры, но для нашей задачи достаточно так.
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
EMBED_URL = "https://gigachat.devices.sberbank.ru/api/v1/embeddings"
DEFAULT_MODEL = "EmbeddingsGigaR"
DEFAULT_SCOPE = "GIGACHAT_API_PERS"


def _normalize(vec: np.ndarray) -> np.ndarray:
    """L2-нормализация: после неё cosine similarity = обычное скалярное произведение."""
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


class GigaChatEmbedder:
    """Эмбеддер на GigaChat Embeddings API с авто-обновлением OAuth-токена."""

    def __init__(self, auth_key: str = None, model: str = DEFAULT_MODEL,
                 scope: str = DEFAULT_SCOPE):
        # .strip(): на Windows .env часто в CRLF, и \r/пробел в ключе ломает base64
        # на стороне сервера ("Can't decode 'Authorization' header").
        self.auth_key = (auth_key or os.getenv("GIGACHAT_API_KEY") or "").strip()
        self.model = model
        self.scope = scope
        self._token = None
        self._token_exp = 0.0  # unix-время (сек), когда токен пора обновить
        if not self.auth_key:
            raise RuntimeError(
                "Не найден ключ GigaChat. Создай файл .env в корне проекта со строкой "
                "GIGACHAT_API_KEY=<Authorization key> (берётся в https://developers.sber.ru/studio)."
            )

    def _refresh_token(self):
        headers = {
            # ВАЖНО: именно Basic (ключ авторизации = base64 от client_id:secret),
            # НЕ Bearer. Bearer здесь даёт 400 Bad Request.
            "Authorization": f"Basic {self.auth_key}",
            "RqUID": str(uuid.uuid4()),  # обязателен валидный UUID
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        resp = requests.post(
            OAUTH_URL, headers=headers, data={"scope": self.scope},
            verify=False, timeout=30,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"OAuth вернул {resp.status_code}. Ответ сервера: {resp.text[:400]}\n"
                f"(отправлен scope={self.scope}). Если в ответе 'invalid scope' — ключ, "
                f"возможно, корпоративный: попробуй scope GIGACHAT_API_CORP или GIGACHAT_API_B2B."
            )
        data = resp.json()
        self._token = data["access_token"]
        # expires_at приходит в миллисекундах (абсолютное время). Обновляем за 60с до конца.
        exp = data.get("expires_at")
        self._token_exp = (exp / 1000.0 - 60) if exp else (time.time() + 25 * 60)

    def _ensure_token(self):
        if not self._token or time.time() >= self._token_exp:
            self._refresh_token()

    def embed_many(self, texts: list[str], max_retries: int = 4) -> list[np.ndarray]:
        """Эмбеддит список текстов одним запросом. Возвращает нормализованные векторы
        в том же порядке. Сам обновляет токен (401) и отступает при rate-limit (429)."""
        texts = list(texts)
        if not texts:
            return []

        last_err = None
        for attempt in range(max_retries):
            self._ensure_token()
            try:
                resp = requests.post(
                    EMBED_URL,
                    headers={
                        "Authorization": f"Bearer {self._token}",
                        "Content-Type": "application/json",
                    },
                    json={"model": self.model, "input": texts},
                    verify=False, timeout=120,
                )
                if resp.status_code == 401:        # токен протух — обновить и повторить
                    self._refresh_token()
                    continue
                if resp.status_code == 429:        # rate limit — экспоненциальный бэкофф
                    time.sleep(2 ** attempt)
                    continue
                if resp.status_code == 402:        # нет квоты/баланса на эмбеддинги
                    raise RuntimeError(
                        "GigaChat Embeddings: 402 Payment Required — у этого ключа нет "
                        "доступной квоты/баланса для эмбеддингов. ВАЖНО: аутентификация прошла "
                        "успешно и запрос корректен (иначе был бы 400) — нужен платный доступ к "
                        "эмбеддингам GigaChat. Бесплатно и локально то же самое даёт FRIDA "
                        "(--backend ollama)."
                    )
                if 400 <= resp.status_code < 500:  # прочие клиентские ошибки — retry не поможет
                    raise RuntimeError(f"GigaChat {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()            # 5xx — уйдёт в retry
                data = resp.json()["data"]
                data = sorted(data, key=lambda d: d.get("index", 0))  # гарантируем порядок
                vecs = [_normalize(np.asarray(d["embedding"], dtype=np.float32)) for d in data]
                if len(vecs) != len(texts):
                    raise RuntimeError(
                        f"GigaChat вернул {len(vecs)} эмбеддингов на {len(texts)} текстов"
                    )
                return vecs
            except requests.RequestException as e:
                last_err = e
                if attempt == max_retries - 1:
                    raise
                time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"GigaChat embeddings: исчерпаны попытки ({last_err})")


# =====================================================================
# СМОУК-ТЕСТ
# =====================================================================
def _smoke_test(words: list[str]):
    emb = GigaChatEmbedder()
    print(f"Модель: {emb.model}")
    t0 = time.time()
    vecs = emb.embed_many(words)
    print(f"✅ Получено {len(vecs)} эмбеддингов, размерность {len(vecs[0])}, "
          f"за {time.time() - t0:.1f}s")
    print("\nКосинусное сходство (1.0 = идентичны):")
    header = " " * 20 + "".join(f"{w[:11]:>13}" for w in words)
    print(header)
    for i, w in enumerate(words):
        row = "".join(f"{float(np.dot(vecs[i], vecs[j])):>13.3f}" for j in range(len(words)))
        print(f"{w[:18]:<20}{row}")


if __name__ == "__main__":
    test_words = sys.argv[1:] or ["Python", "программирование", "машинное обучение", "повар"]
    try:
        _smoke_test(test_words)
    except Exception as e:
        print(f"❌ Ошибка: {type(e).__name__}: {e}")
        print("\nПроверь, что в .env (корень проекта) задан GIGACHAT_API_KEY (Authorization key).")
        sys.exit(1)
