FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && mkdir /data && chown app /data
USER app
ENV DATABASE=/data/edupath.db
EXPOSE 5000
# One process: rate limits and the AI slot pool live in memory.
CMD ["gunicorn", "-w", "1", "--threads", "8", "-b", "0.0.0.0:5000", "app:create_app()"]
