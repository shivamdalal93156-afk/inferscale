FROM python:3.14-slim
WORKDIR /app
COPY runtime.txt .
RUN pip install --no-cache-dir -r runtime.txt
COPY gateway gateway
COPY config config
COPY mock_worker mock_worker
CMD ["python","-m","uvicorn","gateway.main:app","--host","0.0.0.0"]
