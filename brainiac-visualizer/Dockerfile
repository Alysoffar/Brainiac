FROM python:3.11-slim
WORKDIR /app
COPY brainiac-visualizer/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY brainiac-visualizer/ .
COPY brainiac-parser/ /brainiac-parser/
EXPOSE 8080
CMD ["python", "serve.py", "--host", "0.0.0.0", "--port", "8080", "--no-browser"]

