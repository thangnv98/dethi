FROM python:3.12-slim-bookworm

# pandoc: Markdown -> Word (cong thuc LaTeX -> cong thuc Word that)
# libreoffice-writer + libreoffice-math: Word -> PDF (BAT BUOC co libreoffice-math, neu khong cong thuc se bi mat trong PDF)
# fonts-liberation2: font tuong thich Times New Roman, co du dau tieng Viet
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      pandoc libreoffice-writer libreoffice-math \
      fonts-liberation2 fonts-dejavu-core fonts-noto-core \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pillow python-docx img2pdf

WORKDIR /app
COPY app.py reference.docx ./
ENV PORT=8080 HOME=/tmp
EXPOSE 8080
CMD ["python", "app.py"]
