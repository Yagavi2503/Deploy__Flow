FROM python:3.12-slim
WORKDIR /app
COPY app.py .
ARG REVISION=local
ENV REVISION=$REVISION
USER 10001
EXPOSE 8080
CMD ["python", "-B", "app.py"]
