FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    libhdf5-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Decompress HDF5 if shipped as .gz (keeps upload under Railway's 500MB limit)
RUN if [ -f RadComDynamic_augmented.hdf5.gz ]; then \
        gunzip RadComDynamic_augmented.hdf5.gz; \
    fi

RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
