import os

from click import prompt
from flask import Flask, request, redirect, session
from google_auth_oauthlib.flow import Flow
import firebase_admin
from firebase_admin import credentials, firestore


CLIENT_SECRETS_FILE = "client_secret.json"
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']
REDIRECT_URI = 'http://127.0.0.1:8080/oauth2/callback'

cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()


# ---- Flask App ---
app = Flask(__name__)
app.secret_key = 'your-secret-key'

@app.route('/')
def index():
    return '<a href="authorize">Connect your Gmail Account</a>'


@app.route('/authorize')
def authorize():
    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI
    )

    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt= 'consent'
    )

    session['state'] = state
    return redirect(authorization_url)


@app.route('/oauth2/callback')
def oauth2_callback():
    state = session['state']
    flow = Flow.from_client_secrets_file(
        CLIENT_SECRETS_FILE,
        scopes=SCOPES,
        state = state,
        redirect_uri = REDIRECT_URI
    )

    authorization_response = request.url
    flow.fetch_token(authorization_response=authorization_response)

    creds = flow.credentials
    refresh_token = creds.refresh_token

    print(refresh_token)

    user_email = "muhammadatifjaved23@gmail.com"

    user_ref = db.collection('users').document(user_email)
    user_ref.set({
        'refresh_token': refresh_token
    })

    print(f"SUCCESS! Refresh token for {user_email} has been saved to Firestore.")
    return f"<h1>SUCCESS! Your refresh token has been stored securely. You can close this window.</h1>"


if __name__ == '__main__':
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'
    app.run('127.0.0.1',8080)

