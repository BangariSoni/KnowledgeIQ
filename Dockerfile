FROM python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.linux.lock ./
RUN pip install --disable-pip-version-check --no-cache-dir -r requirements.linux.lock && pip check
RUN ln -s "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg && ffmpeg -version
RUN mkdir .local-uploads && chown 10001:10001 .local-uploads
COPY knowledgeiq/ knowledgeiq/
COPY tools/ tools/
COPY samples/eligibility/library/shared/ samples/eligibility/library/shared/
USER 10001:10001
ENTRYPOINT ["python", "-m", "tools.stack"]
