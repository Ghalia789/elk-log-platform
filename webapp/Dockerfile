FROM python:3.11-slim AS flasgger-build

RUN apt-get update \
	&& apt-get install -y --no-install-recommends git \
	&& rm -rf /var/lib/apt/lists/*

RUN git clone --filter=blob:none https://github.com/flasgger/flasgger.git /tmp/flasgger \
	&& git -C /tmp/flasgger checkout 03a87bde7948fa6ef7b2f574f903bdfb631e53e2

RUN pip install --no-cache-dir --only-binary=:all: setuptools==80.9.0 wheel==0.45.1 \
	&& pip wheel --no-cache-dir --no-deps --no-build-isolation /tmp/flasgger --wheel-dir /tmp/flasgger-wheel

FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
COPY --from=flasgger-build /tmp/flasgger-wheel /tmp/flasgger-wheel
RUN pip install --no-cache-dir --only-binary=:all: --no-deps --no-index /tmp/flasgger-wheel/flasgger-*.whl \
	&& rm -rf /tmp/flasgger-wheel \
	&& addgroup --system app \
	&& adduser --system --ingroup app app
COPY . .
RUN mkdir -p /uploads \
	&& chown -R app:app /app /uploads

COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

EXPOSE 8000

USER app

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "app:create_app()"]
