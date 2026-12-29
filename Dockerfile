# The API of the public demo. The page is a separate static site (render.yaml).
FROM python:3.11-slim-bookworm

# One thread: the free server has 0.1 CPU, and every extra thread costs memory
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/srv/backend \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2

WORKDIR /srv/backend
COPY backend/requirements-linux.lock ./
RUN pip install --no-cache-dir --require-hashes --no-deps --only-binary=:all: \
        -r requirements-linux.lock \
    && pip check

COPY backend/app ./app
COPY deploy/fetch_data.py deploy/data-bundle.json /tmp/deploy/
# Empty: the address in data-bundle.json. Another one is only for tests on this computer.
ARG DATA_URL=""
RUN python /tmp/deploy/fetch_data.py /tmp/deploy/data-bundle.json /srv/data "$DATA_URL" \
    && rm -r /tmp/deploy \
    && python -m compileall -q app \
    && useradd --no-create-home --shell /usr/sbin/nologin nyaya \
    && install -d -o nyaya /srv/data/answer_cache
# The app locks the review log here. Without that, it shows no paragraph numbers
RUN chown -R nyaya app/citation/reviews

# ONNX Runtime on Linux reports its use to Microsoft unless this is set
ENV ORT_DISABLE_TELEMETRY=1

USER nyaya
EXPOSE 10000
# No access log: it would store visitors' addresses
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --no-access-log"]
