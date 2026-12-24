from getpass import getpass
import os
if not os.environ.get("DOCUPHOTO_GMAIL_APP_PASSWORD"):
    password = getpass("Gmail app password (press Enter to skip email): ").replace(" ", "")
    if password:
        os.environ["DOCUPHOTO_GMAIL_APP_PASSWORD"] = password
from app import app
app.run(host="127.0.0.1", port=5000, debug=False)
