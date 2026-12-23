FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY xapp/ ./xapp/
COPY web/ ./web/
EXPOSE 8000 8080
CMD ["python", "-u", "-m", "xapp.main"]
