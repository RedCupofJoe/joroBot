# Optional application image. It does not contain model weights.
# Grading sandboxes use a separate image and are not built from this file.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY jorobot ./jorobot
COPY scripts ./scripts
RUN pip install --no-cache-dir .

ENV JOROBOT_HOME=/data
VOLUME ["/data"]
CMD ["python", "-m", "jorobot.idle"]
