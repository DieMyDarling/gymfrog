FROM python:3.13-slim
WORKDIR /work
ENV PYTHONDONTWRITEBYTECODE=1
COPY gymfrog/ gymfrog/
COPY examples/ examples/
ENTRYPOINT ["python", "-m", "gymfrog"]
