import os
import base64
import json
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
import firebase_admin
import functions_framework
from firebase_admin import credentials, firestore
from dotenv import load_dotenv


load_dotenv()



firebase_admin.initialize_app()
db = firestore.client()

@functions_framework.cloud_event
def process_email(cloud_event):
    """
    Triggered by a Pub/Sub message from Gmail Push Notifications.
    :param event:
    :param context:
    :return:
    """

    message_data_encoded = cloud_event.data["message"]["data"]
    pubsub_message = base64.b64decode(message_data_encoded).decode('utf-8')
    message_data = json.loads(pubsub_message)
    user_email = message_data['emailAddress']
    history_id = message_data['historyId']

    print(f"New notification for user: {user_email}")
    
    # Test Firestore write first
    test_doc_ref = db.collection('emails').document('test-' + str(history_id))
    test_data = {
        'test': True,
        'user': user_email,
        'history_id': history_id,
        'timestamp': firestore.firestore.SERVER_TIMESTAMP,
        'subject': 'Test email from Cloud Function',
        'from': 'test@example.com',
        'snippet': 'This is a test write to verify Firestore access'
    }
    
    try:
        test_doc_ref.set(test_data)
        print(f"✅ Successfully wrote test document to Firestore!")
    except Exception as e:
        print(f"❌ Failed to write to Firestore: {e}")
        return

    user_ref = db.collection('users').document(user_email)
    user_doc = user_ref.get()

    if not user_doc.exists:
        print(f"Error: User {user_email} not found in Firestore.")
        return

    user_data = user_doc.to_dict()
    refresh_token = user_data.get('refresh_token')

    if not refresh_token:
        print(f"Error: No refresh token for user {user_email}.")
        return

    # Get the last processed history ID
    last_history_id = user_data.get('last_history_id')
    print(f"Last processed history ID: {last_history_id}, Current history ID: {history_id}")


    CLIENT_ID = os.getenv('CLIENT_ID')
    CLIENT_SECRET = os.getenv('CLIENT_SECRET')


    creds = Credentials(
        None,
        refresh_token= refresh_token,
        token_uri= 'https://oauth2.googleapis.com/token',
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=['https://www.googleapis.com/auth/gmail.readonly']
    )

    try:
        print(f"Building Gmail service for user: {user_email}")
        gmail_service = build('gmail','v1', credentials=creds)

        # Use the last processed history ID as start, or current-1 if no last ID
        start_history_id = last_history_id if last_history_id else str(int(history_id) - 1)
        
        print(f"Fetching history from start_history_id: {start_history_id} to current: {history_id}")
        history = gmail_service.users().history().list(
            userId = 'me',
            startHistoryId = start_history_id,
            historyTypes = ['messageAdded']
        ).execute()

        print(f"History response: {history}")

        if 'history' not in history:
            print("No history found, checking recent messages instead...")
            # Fallback: check recent messages in INBOX
            recent_messages = gmail_service.users().messages().list(
                userId='me',
                labelIds=['INBOX'],
                maxResults=3
            ).execute()
            
            if 'messages' in recent_messages:
                print(f"Found {len(recent_messages['messages'])} recent messages")
                for msg in recent_messages['messages']:
                    msg_id = msg['id']
                    
                    # Check if already stored
                    existing = db.collection('emails').document(msg_id).get()
                    if existing.exists:
                        print(f"Message {msg_id} already exists")
                        continue
                    
                    # Get message details
                    message = gmail_service.users().messages().get(userId='me', id=msg_id, format='metadata').execute()
                    
                    headers = message.get('payload',{}).get('headers',[])
                    subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), 'No Subject')
                    sender = next((h['value'] for h in headers if h['name'].lower() == 'from'), 'No Sender')
                    
                    email_data = {
                        'user': user_email,
                        'subject': subject,
                        'from': sender,
                        'snippet': message.get('snippet',''),
                        'received_timestamp': firestore.firestore.SERVER_TIMESTAMP
                    }
                    
                    db.collection('emails').document(msg_id).set(email_data)
                    print(f"Stored recent email: {subject}")
            
            # Update history ID even if no new emails found
            user_ref.update({'last_history_id': history_id})
            print(f"Updated last_history_id to: {history_id}")
            return

        print(f"Processing {len(history['history'])} history items")
        added_messages = []
        for item in history['history']:
            if 'messagesAdded' in item:
                for msg_added in item['messagesAdded']:
                    added_messages.append(msg_added['message'])
        
        print(f"Found {len(added_messages)} new messages to process")

        for msg in added_messages:
            msg_id = msg['id']
            message = gmail_service.users().messages().get(userId='me', id=msg_id, format='metadata').execute()

            headers = message.get('payload',{}).get('headers',[])
            subject = next((h['value'] for h in headers if h['name'].lower() == 'subject'), 'No Subject')
            sender = next((h['value'] for h in headers if h['name'].lower() == 'from'), 'No Sender')

            email_data = {
                'user':user_email,
                'subject':subject,
                'from': sender,
                'snippet': message.get('snippet',''),
                'received_timestamp': firestore.firestore.SERVER_TIMESTAMP
            }

            db.collection('emails').document(msg_id).set(email_data)
            print(f"Stored email: {subject}")

        # Update the last processed history ID
        user_ref.update({'last_history_id': history_id})
        print(f"Updated last_history_id to: {history_id}")

    except Exception as e:
        print(f"An error occurred: {e}")

