# Credential Encryption Setup Guide

## Overview

Your trading bot now includes **end-to-end encryption** for all sensitive credentials and API keys using **Fernet symmetric encryption** (256-bit AES).

### What Gets Encrypted?
- ✅ Zerodha API Key
- ✅ Zerodha API Secret
- ✅ Zerodha Username
- ✅ Zerodha Password
- ✅ Access Tokens
- ✅ Any other sensitive configuration

---

## Quick Start (3 Steps)

### Step 1: Install Encryption Dependencies

```bash
# Add cryptography to your requirements
pip install cryptography

# Or install all requirements
pip install -r requirements.txt
```

### Step 2: Run Encryption Setup

```bash
# Run the encryption script (ONE TIME ONLY)
python encrypt_credentials.py
```

**Expected Output:**
```
======================================================================
Zerodha Trading Agent - Credential Encryption Setup
======================================================================

Reading credentials from .env...
✓ Found 6 unencrypted credentials:
    • ZERODHA_API_KEY
    • ZERODHA_API_SECRET
    • ZERODHA_USERNAME
    • ZERODHA_PASSWORD
    • ZERODHA_ACCESS_TOKEN
    • FLASK_SECRET_KEY

Proceed with encryption? (yes/no): yes

[1/4] Initializing encryption system...
      ✓ Encryption system ready
[2/4] Encrypting credentials...
      ✓ Encrypted 6 credentials
[3/4] Saving encrypted credentials to .env.encrypted...
      ✓ Saved encrypted credentials
[4/4] Verifying encryption key...
      ✓ Encryption key created (44 bytes)

======================================================================
✓ ENCRYPTION SETUP COMPLETE!
======================================================================

📁 Files created:
   • .encryption_key       (your encryption key - KEEP SAFE!)
   • .env.encrypted        (encrypted credentials)

⚠️  IMPORTANT SECURITY STEPS:
   1. Add .encryption_key to .gitignore (CRITICAL!)
   2. Store .encryption_key in a secure location (backup)
   3. Delete .env after verifying .env.encrypted works
   4. Never commit .encryption_key to version control!
   5. Never share .encryption_key or .env.encrypted together

📋 Next steps:
   1. Update main.py to use CredentialEncryption ✓ (Already done!)
   2. Test the app with: python main.py
   3. Verify all features work correctly
   4. Delete .env (you have .env.encrypted now)

🔒 Your credentials are now encrypted!
   Encryption method: Fernet (symmetric)
   Key size: 256-bit
```

### Step 3: Configure Git and Clean Up

Add to `.gitignore`:
```bash
# ===== ENCRYPTION & SECURITY =====
.encryption_key
.env
.env.local
.env.*.local

# DO NOT commit:
# - .encryption_key (your decryption key!)
# - .env (plain text credentials)
# - .env.encrypted (in combination with .encryption_key)
```

Delete plain text credentials:
```bash
# After verifying .env.encrypted works with the app:
rm .env
# or on Windows:
del .env
```

---

## File Structure

### 1. `.encryption_key` (KEEP SECRET!)
- **Location:** Root of project
- **Content:** Your encryption key (44 bytes, base64-encoded)
- **Permissions:** Must be readable by app only (chmod 600)
- **Backup:** Store securely in password manager / secure backup
- **Risk:** If leaked, all encrypted files can be decrypted!
- **Action:** Add to `.gitignore`, NEVER commit

### 2. `.env.encrypted` (Safe to commit)
- **Location:** Root of project
- **Content:** Encrypted credentials (format: `KEY=ENC:encrypted_value_here`)
- **Permissions:** Can be public / committed to git
- **Backup:** Can be backed up normally
- **Risk:** Useless without `.encryption_key`
- **Action:** Can be committed to version control

### 3. `.env` (Original, DEPRECATED)
- **Location:** Root of project
- **Status:** No longer needed after encryption
- **Action:** Delete after verifying encrypted version works
- **Risk:** Plain text credentials exposed!

---

## Encryption Implementation

### Architecture

```
Plain Text Credentials (.env)
         ↓
     [User runs: python encrypt_credentials.py]
         ↓
  CredentialEncryption.py processes:
  - Reads .env
  - Generates/loads .encryption_key
  - Encrypts each credential using Fernet
  - Saves to .env.encrypted
         ↓
Encrypted Credentials (.env.encrypted)
+
Encryption Key (.encryption_key)
         ↓
     [App starts: python main.py]
         ↓
  CredentialEncryption.load_encrypted_env():
  - Loads .encryption_key
  - Reads .env.encrypted
  - Decrypts each credential
  - Populates os.environ
         ↓
  App uses decrypted credentials from os.environ
```

### Key Components

**File:** `src/utils/encryption.py`

```python
class CredentialEncryption:
    """Handles encryption/decryption of credentials"""
    
    # Methods:
    - __init__()                           # Initialize cipher
    - _get_or_create_key()                 # Manage .encryption_key
    - encrypt_value(value)                 # Encrypt single value
    - decrypt_value(encrypted_value)       # Decrypt single value
    - encrypt_credentials(dict)            # Encrypt multiple values
    - decrypt_credentials(dict)            # Decrypt multiple values
    - save_encrypted_env(dict)             # Save to .env.encrypted
    - load_encrypted_env()                 # Load from .env.encrypted
```

**File:** `main.py` (Updated)

```python
from src.utils.encryption import CredentialEncryption

def load_environment():
    """Load environment with encryption support"""
    try:
        encryptor = CredentialEncryption()
        encrypted_env = encryptor.load_encrypted_env()
        
        if encrypted_env:
            # Load encrypted credentials
            for key, value in encrypted_env.items():
                os.environ[key] = value
            logger.info("✓ Loaded encrypted credentials from .env.encrypted")
        else:
            # Fall back to plain text
            load_dotenv()
            logger.info("ℹ Loaded plain text credentials from .env")
    except Exception as e:
        logger.warning(f"⚠ Encryption error, falling back: {str(e)}")
        load_dotenv()
```

---

## Usage Examples

### Example 1: Initial Setup (First Time)

```bash
# 1. Create .env with plain text credentials
echo "ZERODHA_API_KEY=<your_api_key>" >> .env
echo "ZERODHA_API_SECRET=<your_api_secret>" >> .env
echo "ZERODHA_USERNAME=<your_user_id>" >> .env
echo "ZERODHA_PASSWORD=<your_password>" >> .env

# 2. Run encryption (one-time)
python encrypt_credentials.py

# 3. Verify encrypted version works
python main.py

# 4. Delete plain text
rm .env

# 5. Add encryption key to gitignore
echo ".encryption_key" >> .gitignore
```

### Example 2: Using Encrypted Credentials in Code

```python
# Your code just uses os.environ normally
# Decryption happens automatically on app startup

import os

api_key = os.getenv('ZERODHA_API_KEY')  # Already decrypted!
api_secret = os.getenv('ZERODHA_API_SECRET')  # Already decrypted!

# Works exactly the same as before, but encrypted on disk
```

### Example 3: Adding New Encrypted Credentials

If you need to add a new secret after initial encryption:

```python
from src.utils.encryption import CredentialEncryption

encryptor = CredentialEncryption()

# 1. Add to .env.encrypted manually or read current
current = encryptor.load_encrypted_env()

# 2. Add new value
current['NEW_SECRET_KEY'] = 'my_secret_value'

# 3. Encrypt and save
encrypted = encryptor.encrypt_credentials(current)
encryptor.save_encrypted_env(encrypted)
```

---

## Security Best Practices

### ✅ DO:

1. **Generate unique encryption key per environment:**
   ```bash
   # Build server: Run encrypt_credentials.py
   # Test server: Run encrypt_credentials.py (generates new key)
   # Production: Run encrypt_credentials.py (generates new key)
   # Different keys = Complete isolation
   ```

2. **Backup encryption key securely:**
   - Use password manager (1Password, LastPass)
   - Use encrypted backup service
   - Multiple isolated backup locations

3. **Add to .gitignore immediately:**
   ```bash
   echo ".encryption_key" >> .gitignore
   ```

4. **Rotate credentials periodically:**
   - Regenerate API keys in Zerodha
   - Re-run `encrypt_credentials.py`

5. **Use different passwords for different services:**
   - Never reuse same password across systems

### ❌ DON'T:

1. **Never commit .encryption_key to git**
   - If accidentally committed, regenerate all credentials
   - Treat as security incident

2. **Never share .encryption_key with .env.encrypted**
   - If both shared, encryption is bypassed
   - Keep key separate from encrypted files

3. **Never use weak .encryption_key**
   - Uses Fernet (secure) - automatic strong key

4. **Never hardcode secrets in code**
   - Only use os.getenv() for secrets

5. **Never disable encryption in production**
   - Always use encrypted credentials in production

---

## Troubleshooting

### Problem: "encryption key not found"

**Solution:**
```bash
# Re-run encryption setup to regenerate key
python encrypt_credentials.py
```

### Problem: "Failed to decrypt value"

**Possible Causes:**
1. Wrong `.encryption_key` file
2. `.env.encrypted` was modified
3. Corruption during file transfer

**Solution:**
```bash
# 1. Verify .encryption_key exists and is readable
ls -la .encryption_key

# 2. Verify .env.encrypted exists
ls -la .env.encrypted

# 3. If corrupted, re-encrypt from backup .env
python encrypt_credentials.py

# 4. If no backup, regenerate credentials
# - Update .env with new credentials
# - Re-run encrypt_credentials.py
```

### Problem: "ModuleNotFoundError: No module named 'cryptography'"

**Solution:**
```bash
pip install cryptography==41.0.0
```

### Problem: I accidentally deleted .encryption_key!

**Recovery:**
1. Check if you have a backup
2. If backed up, restore from backup
3. If no backup:
   - You **cannot** decrypt existing .env.encrypted
   - Delete .env.encrypted
   - Create new .env with fresh credentials
   - Run `encrypt_credentials.py` to generate new key

---

## Encryption Specifications

| Property | Value |
|----------|-------|
| **Algorithm** | Fernet (HMAC + AES) |
| **Key Size** | 256-bit |
| **IV Size** | 128-bit (random per encryption) |
| **Authentication** | HMAC-SHA256 (prevents tampering) |
| **Timestamp** | Included in ciphertext |
| **Format** | Base64 encoded |
| **Library** | cryptography.io |
| **Security Level** | ⭐⭐⭐⭐⭐ (Industry Standard) |

---

## Migration from Plain Text

### Scenario: You have .env with plain text credentials

```bash
# Before:
.env                    (plain text credentials)
.env.encrypted          (doesn't exist)
.encryption_key         (doesn't exist)

# Run encryption
python encrypt_credentials.py

# After:
.env                    (keep for reference / backup)
.env.encrypted          (encrypted credentials) ✓
.encryption_key         (your encryption key) ✓

# Verify app works
python main.py

# Cleanup
rm .env                 (delete plain text)
```

---

## API Reference

### CredentialEncryption Class

#### `__init__()`
Initialize encryption system. Auto-creates or loads `.encryption_key`.

```python
from src.utils.encryption import CredentialEncryption

encryptor = CredentialEncryption()
```

#### `encrypt_value(value: str) -> str`
Encrypt a single value.

```python
encrypted = encryptor.encrypt_value("my_secret")
# Returns: "gAAAAABl..."
```

#### `decrypt_value(encrypted_value: str) -> str`
Decrypt a single value.

```python
decrypted = encryptor.decrypt_value("gAAAAABl...")
# Returns: "my_secret"
```

#### `encrypt_credentials(credentials: Dict[str, str]) -> Dict[str, str]`
Encrypt multiple credentials.

```python
creds = {
    'API_KEY': 'abc123',
    'API_SECRET': 'xyz789'
}
encrypted = encryptor.encrypt_credentials(creds)
# Returns: {'API_KEY': 'gAAAAABl...', 'API_SECRET': 'gAAAAABm...'}
```

#### `decrypt_credentials(encrypted_credentials: Dict[str, str]) -> Dict[str, str]`
Decrypt multiple credentials.

```python
encrypted_creds = {'API_KEY': 'gAAAAABl...', 'API_SECRET': 'gAAAAABm...'}
decrypted = encryptor.decrypt_credentials(encrypted_creds)
# Returns: {'API_KEY': 'abc123', 'API_SECRET': 'xyz789'}
```

#### `save_encrypted_env(encrypted_data: Dict[str, str]) -> bool`
Save encrypted credentials to `.env.encrypted`.

```python
success = encryptor.save_encrypted_env(encrypted_creds)
# Writes .env.encrypted with format: KEY=ENC:value
```

#### `load_encrypted_env() -> Optional[Dict[str, str]]`
Load and decrypt credentials from `.env.encrypted`.

```python
decrypted = encryptor.load_encrypted_env()
# Returns: {'API_KEY': 'abc123', 'API_SECRET': 'xyz789'}
```

---

## Testing Encryption

### Test 1: Verify Encryption Works

```python
from src.utils.encryption import CredentialEncryption

# Create encryptor
enc = CredentialEncryption()

# Test get or create key
key1 = enc._get_or_create_key()
print(f"✓ Encryption key loaded: {len(key1)} bytes")

# Test single value encryption
original = "test_secret_value"
encrypted = enc.encrypt_value(original)
decrypted = enc.decrypt_value(encrypted)

print(f"✓ Original: {original}")
print(f"✓ Encrypted: {encrypted[:50]}...")
print(f"✓ Decrypted: {decrypted}")
assert original == decrypted, "Encryption/Decryption failed!"
```

### Test 2: Verify File Operations

```python
import os
from src.utils.encryption import CredentialEncryption

# Verify files exist after setup
enc = CredentialEncryption()

key_exists = os.path.exists('.encryption_key')
print(f"✓ .encryption_key exists: {key_exists}")

if os.path.exists('.env.encrypted'):
    env_size = os.path.getsize('.env.encrypted')
    print(f"✓ .env.encrypted exists: {env_size} bytes")
```

### Test 3: Verify App Integration

```bash
# Start app (should load encrypted credentials)
python main.py

# Check logs for:
# ✓ Loaded encrypted credentials from .env.encrypted

# Verify API works
curl http://localhost:5000/api/info
```

---

## Deployment

### Production Environment Setup

```bash
# 1. On build/deployment machine:
cd /path/to/project

# 2. Create .env with credentials (temporary)
echo "ZERODHA_API_KEY=..." > .env

# 3. Encrypt credentials
python encrypt_credentials.py

# 4. Verify .env.encrypted and .encryption_key created
ls -la .env.encrypted .encryption_key

# 5. Store .encryption_key securely
# - Use AWS Secrets Manager / HashiCorp Vault / equivalent
# - Mount as encrypted file at runtime

# 6. Deploy .env.encrypted to server (safe to commit)
git add .env.encrypted

# 7. Deploy .encryption_key separately (use secrets manager)
# DO NOT commit .encryption_key to git

# 8. On production server:
# - .env.encrypted: deployed via git
# - .encryption_key: injected via secrets manager at runtime

# 9. Start application
python main.py  # Loads .encryption_key from env / file

# 10. Verify
curl https://api.example.com/api/info
```

### Environment Variables

If using secrets manager, inject `.encryption_key` content as environment variable:

```python
# Alternative: Load key from environment variable
ENCRYPTION_KEY_ENV = os.getenv('ENCRYPTION_KEY_CONTENT')

if ENCRYPTION_KEY_ENV:
    # Write to temporary file
    with open('.encryption_key', 'w') as f:
        f.write(ENCRYPTION_KEY_ENV)
    # Proceed with normal encryption
```

---

## Summary

| After Encryption | Before | After |
|------------------|--------|-------|
| **Plain Text Credentials** | ✓ .env | ✗ Deleted |
| **Encrypted Credentials** | ✗ N/A | ✓ .env.encrypted |
| **Encryption Key** | ✗ N/A | ✓ .encryption_key |
| **Security Level** | 🔴 High Risk | 🟢 Secure |
| **Risk of Breach** | Credentials exposed | Only .encryption_key matters |
| **Version Control** | ❌ Never | ✓ .env.encrypted only |

---

## Questions?

For more information:
- See `src/utils/encryption.py` for implementation details
- See `main.py` for integration example
- Check logs during startup for encryption status

**Status: ✅ Encryption Ready!**

Your credentials are now secure. Run `python encrypt_credentials.py` to activate.
