FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only copy source — tests are not needed at runtime
COPY src/ src/

ARG IAM_SUBPATH=/iam
ENV IAM_SUBPATH=$IAM_SUBPATH

CMD ["python", "src/main.py"]
