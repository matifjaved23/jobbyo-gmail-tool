import os
import json
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import firebase_admin
from firebase_admin import credentials, firestore


if not firebase_admin._apps:
    cred = credentials.Certificate("serviceAccountKey.json")
    firebase_admin.initialize_app(cred)

db = firestore.client()

CLIENT_ID = os.getenv('CLIENT_ID')
CLIENT_SECRET = os.getenv('CLIENT_SECRET')
PUB_SUB_TOPIC = os.getenv('PUB_SUB_TOPIC')



def setup_gmail_watch(user_email):
    user_ref = db.collection('users').document(user_email)
    user_doc = user_ref.get()

    if not user_doc.exists:
        print(f"Error: User {user_email} not found in Firestore.")
        return False
    refresh_token = user_doc.to_dict().get('refresh_token')

    if not refresh_token:
        print(f"Error: No refresh token for user {user_email}. Please authorize first.")
        return False

    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri='https://oauth2.googleapis.com/token',
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=['https://www.googleapis.com/auth/gmail.readonly']
    )

    try:
        gmail_service = build('gmail','v1',credentials=creds)

        request_body = {
            'topicName': PUB_SUB_TOPIC,
            'labelIds': ['INBOX'],

        }

        response = gmail_service.users().watch(userId='me',body= request_body).execute()
        print(f"Gmail watch established for {user_email}:{json.dumps(response,indent=2)}")
        return True

    except Exception as e:
        print(f"An error occurred while setting up watch for {user_email}: {e}")
        return False

if __name__ == '__main__':
    target_user_email = 'muhammadatifjaved23@gmail.com'
    setup_gmail_watch(target_user_email)