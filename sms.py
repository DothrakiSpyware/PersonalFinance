"""Twilio MMS send."""
import os
from twilio.rest import Client


def send_mms(image_url: str, body: str = "") -> str:
    client = Client(
        os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    )
    msg = client.messages.create(
        to=os.environ["MY_PHONE_NUMBER"],
        from_=os.environ["TWILIO_FROM_NUMBER"],
        body=body,
        media_url=[image_url],
    )
    return msg.sid
