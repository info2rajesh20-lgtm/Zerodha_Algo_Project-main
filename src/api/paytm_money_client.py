import requests

class PaytmMoneyAPIClient:
    """
    Client for interacting with Paytm Money APIs.
    """
    BASE_URL = "https://developer.paytmmoney.com"

    def __init__(self, api_key, api_secret, user_id=None, access_token=None):
        self.api_key = api_key
        self.api_secret = api_secret
        self.user_id = user_id
        self.access_token = access_token

    def get_login_url(self, state_key="xyz123"):
        """
        Generate the Paytm Money login URL for the user to authenticate in the browser.
        After login, the broker redirects to the callback configured in the Paytm app setup
        with request_token in the query string.
        """
        return f"https://login.paytmmoney.com/merchant-login?apiKey={self.api_key}&state={state_key}"

    def generate_session(self, request_token):
        """
        Exchange the request_token for an access_token (session).
        """
        if not request_token:
            raise TypeError("Request token is required")

        url = f"{self.BASE_URL}/accounts/v2/gettoken"
        payload = {
            "api_key": self.api_key,
            "api_secret_key": self.api_secret,
            "request_token": request_token
        }
        resp = requests.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        self.access_token = data.get("access_token")
        self.user_id = data.get("user_id", self.user_id)
        return data

    def get_holdings(self):
        """
        Fetch holdings/portfolio for the authenticated user.
        """
        url = f"{self.BASE_URL}/holdings/v1/get-user-holdings-data"
        headers = {
            "Content-Type": "application/json",
            "x-jwt-token": self.access_token,
            "openapi-client-src": "sdk",
        }
        resp = requests.get(url, headers=headers)
        resp.raise_for_status()
        return resp.json()

    # Add more methods as needed (orders, positions, etc.)
