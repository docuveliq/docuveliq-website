
from flask import Flask, render_template, request, send_file, abort, redirect, url_for
from pathlib import Path
from io import BytesIO
import os, tempfile, subprocess, shutil, zipfile, re, smtplib, ssl
from email.message import EmailMessage
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

BASE = Path(__file__).resolve().parent
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024
PAGES = {p.name for p in (BASE / 'templates').glob('*.html')}
EMAIL = 'docuveliq.support@gmail.com'
Image.MAX_IMAGE_PIXELS = 25_000_000

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/<page>')
def show_page(page):
    if page not in PAGES:
        abort(404)
    return render_template(page)

def download(data, name, mime='application/octet-stream'):
    return send_file(BytesIO(data), as_attachment=True, download_name=name, mimetype=mime)

def uploaded(field):
    f = request.files.get(field)
    if not f or not f.filename:
        raise ValueError('Select a file first.')
    return f

def pdf_file(f):
    if not f.filename.lower().endswith('.pdf'):
        raise ValueError('Select a PDF file.')
    return f.read()

def image_file(f):
    im = Image.open(f.stream)
    if im.format not in ('JPEG','PNG','WEBP'):
        raise ValueError('Select a JPG, PNG or WebP image.')
    im.load()
    return ImageOps.exif_transpose(im)

def number(name, default):
    n = int(request.form.get(name) or default)
    if not 1 <= n <= 6000:
        raise ValueError('Dimensions must be between 1 and 6000 pixels.')
    return n

def image_bytes(im, fmt, quality=90):
    out = BytesIO()
    if fmt == 'JPEG':
        if im.mode in ('RGBA','LA') or 'transparency' in im.info:
            rgba = im.convert('RGBA')
            bg = Image.new('RGB', im.size, 'white')
            bg.paste(rgba, mask=rgba.getchannel('A'))
            im = bg
        else:
            im = im.convert('RGB')
    im.save(out, format=fmt, **({'quality':quality, 'optimize':True} if fmt == 'JPEG' else {'quality':quality} if fmt == 'WEBP' else {}))
    return out.getvalue()

@app.route('/merge-pdf', methods=['GET','POST'])
def merge_pdf():
    if request.method == 'GET':
        return render_template('merge-pdf.html')
    try:
        files = [f for f in request.files.getlist('pdfs') if f.filename]
        if len(files) < 2:
            raise ValueError('Select at least two PDF files.')
        writer = PdfWriter()
        for f in files:
            writer.append(PdfReader(BytesIO(pdf_file(f))))
        out = BytesIO()
        writer.write(out)
        writer.close()
        return download(out.getvalue(), 'merged.pdf', 'application/pdf')
    except Exception:
        return 'Could not merge these PDFs. Check that they are valid and not password protected.', 400

def target_bytes():
    value = request.form.get('targetSize', '').strip()
    if not value:
        return None
    unit = request.form.get('targetUnit', 'KB')
    if unit not in ('KB', 'MB'):
        raise ValueError('Choose KB or MB.')
    try:
        n = float(value) * (1024 if unit == 'KB' else 1024**2)
        if not 1 <= n <= 50 * 1024**2:
            raise ValueError()
        return int(n)
    except (ValueError, OverflowError):
        raise ValueError('Enter a target between 1 byte and 50 MB.')

def compress_image(im, quality, limit):
    # JPEG output; reduce dimensions only if needed to approach the limit.
    best = image_bytes(im, 'JPEG', quality)
    if limit is None or len(best) <= limit:
        return best
    current = im.copy()
    for _ in range(12):
        for q in (quality, max(10, quality-15), 10):
            data = image_bytes(current, 'JPEG', q)
            if len(data) < len(best):
                best = data
            if len(data) <= limit:
                return data
        if current.size == (1, 1):
            break
        current = current.resize((max(1, int(current.width*.75)), max(1, int(current.height*.75))), Image.Resampling.LANCZOS)
    return best

def compress_pdf(data, quality, limit):
    import fitz
    with fitz.open(stream=data, filetype='pdf') as doc:
        if doc.needs_pass or len(doc) > 100:
            raise ValueError('Use an unlocked PDF with at most 100 pages.')
        best = doc.tobytes(garbage=4, deflate=True)
        if limit is not None and len(best) <= limit:
            return best
        # Raster fallback: may remove selectable text, links and forms.
        for scale, q in ((1.5, quality), (1, max(20, quality-15)), (.75, 35), (.5, 20)):
            with fitz.open() as out:
                for page in doc:
                    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                    img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                    jpg = image_bytes(img, 'JPEG', q)
                    dest = out.new_page(width=page.rect.width, height=page.rect.height)
                    dest.insert_image(dest.rect, stream=jpg)
                candidate = out.tobytes(garbage=4, deflate=True)
            if len(candidate) < len(best):
                best = candidate
            if limit is None or len(best) <= limit:
                break
        return best

@app.post('/process/<tool>')
def process(tool):
    try:
        if tool == 'split-pdf':
            reader = PdfReader(BytesIO(pdf_file(uploaded('file'))))
            out = BytesIO()
            with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
                for i, page in enumerate(reader.pages, 1):
                    w = PdfWriter()
                    w.add_page(page)
                    b = BytesIO()
                    w.write(b)
                    archive.writestr(f'page-{i}.pdf', b.getvalue())
            return download(out.getvalue(), 'split-pages.zip', 'application/zip')
        if tool == 'compress-pdf':
            data = pdf_file(uploaded('file'))
            quality = {'high':85,'medium':65,'low':40}.get(request.form.get('quality'),65)
            result = compress_pdf(data, quality, target_bytes())
            return download(result, 'compressed.pdf', 'application/pdf')
        if tool == 'pdf-to-images':
            import fitz
            fmt = request.form.get('imageFormat','png')
            if fmt not in ('png','jpg'):
                raise ValueError('Choose PNG or JPG.')
            data = pdf_file(uploaded('file'))
            out = BytesIO()
            with fitz.open(stream=data, filetype='pdf') as doc, zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as archive:
                if len(doc) > 100:
                    raise ValueError('Maximum 100 pages per conversion.')
                for i, page in enumerate(doc, 1):
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.5,1.5), alpha=False)
                    archive.writestr(f'page-{i}.{fmt}', pix.tobytes('png' if fmt == 'png' else 'jpeg'))
            return download(out.getvalue(), 'images.zip', 'application/zip')
        if tool == 'pdf-to-word':
            from pdf2docx import Converter
            with tempfile.TemporaryDirectory() as d:
                src, dst = Path(d)/'input.pdf', Path(d)/'output.docx'
                src.write_bytes(pdf_file(uploaded('file')))
                cv = Converter(str(src))
                try:
                    cv.convert(str(dst))
                finally:
                    cv.close()
                return download(dst.read_bytes(), 'converted.docx')
        if tool == 'word-to-pdf':
            f = uploaded('file')
            ext = Path(f.filename).suffix.lower()
            if ext not in ('.doc','.docx'):
                raise ValueError('Select a DOC or DOCX file.')
            exe = shutil.which('soffice') or shutil.which('soffice.com')
            if not exe:
                candidate = Path('C:/Program Files/LibreOffice/program/soffice.com')
                if candidate.exists():
                    exe = str(candidate)
            if not exe:
                raise ValueError('Install LibreOffice to convert Word files.')
            with tempfile.TemporaryDirectory() as d:
                src = Path(d)/('input'+ext)
                f.save(src)
                subprocess.run([exe, '-env:UserInstallation='+Path(d,'profile').as_uri(), '--headless','--convert-to','pdf','--outdir',d,str(src)], check=True, timeout=120, capture_output=True)
                return download(Path(d,'input.pdf').read_bytes(),'converted.pdf','application/pdf')
        if tool == 'image-to-pdf':
            files = [f for f in request.files.getlist('file') if f.filename]
            if not files:
                raise ValueError('Select images first.')
            images = []
            for f in files:
                im = image_file(f).convert('RGB')
                size = request.form.get('pageSize','A4')
                if size in ('A4','Letter'):
                    dims = (1240,1754) if size == 'A4' else (1275,1650)
                    im.thumbnail(dims, Image.Resampling.LANCZOS)
                    page = Image.new('RGB', dims, 'white')
                    page.paste(im, ((dims[0]-im.width)//2,(dims[1]-im.height)//2))
                    im = page
                images.append(im)
            b = BytesIO()
            images[0].save(b, 'PDF', save_all=True, append_images=images[1:])
            return download(b.getvalue(),'images.pdf','application/pdf')
        if tool not in ('image-converter','image-compressor','image-resizer','signature-resizer','passport-photo'):
            raise ValueError('Unknown tool.')
        im = image_file(uploaded('file'))
        fmt = 'JPEG'
        quality = 90
        if tool == 'image-converter':
            fmt = {'image/jpeg':'JPEG','image/png':'PNG','image/webp':'WEBP'}.get(request.form.get('format'), 'JPEG')
        if tool == 'image-compressor':
            quality = {'high':85,'medium':65,'low':40}.get(request.form.get('quality'),65)
        if tool in ('image-resizer','signature-resizer'):
            w = number('width', im.width)
            h = number('height', im.height)
            if tool == 'image-resizer' and request.form.get('keepRatio'):
                im.thumbnail((w,h),Image.Resampling.LANCZOS)
            else:
                im = im.resize((w,h),Image.Resampling.LANCZOS)
        if tool == 'passport-photo':
            size = request.form.get('photoSize','35x45')
            if size == 'custom':
                raise ValueError('Choose a preset photo size.')
            dims = (413,531) if size == '35x45' else (600,600)
            im = ImageOps.fit(im,dims,method=Image.Resampling.LANCZOS)
        data = compress_image(im, quality, target_bytes()) if tool == 'image-compressor' else image_bytes(im,fmt,quality)
        if tool == 'signature-resizer':
            limit = int(request.form.get('maxSize','20')) * 1024
            for q in (80,65,50,35,20,10):
                if len(data) <= limit:
                    break
                data = image_bytes(im,'JPEG',q)
            if len(data) > limit:
                raise ValueError('Cannot meet size limit at these dimensions. Try smaller dimensions.')
        ext = {'JPEG':'jpg','PNG':'png','WEBP':'webp'}[fmt]
        return download(data,tool+'.'+ext,'image/'+('jpeg' if fmt == 'JPEG' else ext))
    except ValueError as e:
        return str(e), 400
    except Exception:
        app.logger.exception('Processing failed')
        return 'Processing failed. Check the file and required software, then try again.', 400

@app.post('/send-contact')
def send_contact():
    name = request.form.get('name','').strip()
    email = request.form.get('email','').strip()
    subject = request.form.get('subject','').strip()
    message = request.form.get('message','').strip()
    if not name or not subject or not message or len(message)>5000 or len(name)>100 or len(subject)>150 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254 or any(c in name+subject+email for c in '\r\n'):
        return 'Please check your contact details.', 400
    password = os.environ.get('DOCUPHOTO_GMAIL_APP_PASSWORD','')
    if not password:
        return 'Email is not configured yet. Please use the email link on this page.', 503
    msg = EmailMessage()
    msg['From'] = EMAIL
    msg['To'] = EMAIL
    msg['Reply-To'] = email
    msg['Subject'] = 'Website contact: '+subject
    msg.set_content(f'Name: {name}\nEmail: {email}\n\n{message}')
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=20) as smtp:
            smtp.login(EMAIL,password)
            smtp.send_message(msg)
    except Exception:
        return 'Email could not be sent. Please try again later.', 502
    return 'Message sent successfully.'

if __name__ == '__main__':
    app.run(host='127.0.0.1',port=5000,debug=False)
