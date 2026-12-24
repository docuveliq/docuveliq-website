Docuveliq - local development build

Windows: open Command Prompt in this folder.
py -3.14 -m venv .venv
.venv\\Scripts\\activate
python -m pip install -r requirements.txt
python start.py
Open http://127.0.0.1:5000/

At startup enter a Gmail App Password (not your regular password) to enable
contact email, or press Enter to skip. The password is not saved by start.py.
The Gmail account must support app passwords and have 2-Step Verification.
Email delivery requires internet and is not tested in this build.
Word to PDF requires LibreOffice installed and soffice on PATH or in the
standard Windows installation folder.

Local development only. Before public deployment add rate limiting, CSRF
protection, malware and resource controls, production hosting, and review
privacy and terms. Test each tool with non-sensitive files first.
PDF compression is stream compression and may not reduce every file.
PDF to Word layout may differ; scanned PDFs may require OCR.
Passport photo cropping does not guarantee acceptance by any authority.
Custom passport sizes are not implemented; choose a preset.
