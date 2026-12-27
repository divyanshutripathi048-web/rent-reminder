# Rent Reminder

A small Flask app that helps a landlord track rent and remind tenants.

## Features
- Password login
- Add and remove tenants, each with their own rent date
- Month-wise pending rent with a Paid button
- Automatic reminder every 3 days until paid (test mode: printed in the terminal)
- Button that opens WhatsApp with the reminder message ready to send

## Run
```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

Set the `APP_PASSWORD` environment variable to change the default password.
`TEST = True` in `app.py` shortens the reminder gap to 1 minute.

## Next
- Automatic sending through the WhatsApp Cloud API
- Online hosting
