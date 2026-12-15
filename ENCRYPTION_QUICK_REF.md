# Encryption Quick Reference

## 🔐 Securing Your Credentials

### One-Time Setup (2 minutes)

```bash
# 1. Install encryption library
pip install cryptography

# 2. Run encryption setup
python encrypt_credentials.py

# 3. It will:
#    ✓ Generate .encryption_key (your decryption key)
#    ✓ Create .env.encrypted (encrypted credentials)
#    ✓ Ask you to confirm

# 4. Follow the steps:
#    ✓ Add .encryption_key to .gitignore
#    ✓ Test: python main.py
#    ✓ Delete: rm .env
#    ✓ Done!
```

---

## Files Created/Modified

### ✅ New Files

| File | Purpose | Size |
|------|---------|------|
| `src/utils/encryption.py` | Encryption library | 180 lines |
| `encrypt_credentials.py` | One-time setup script | 110 lines |
| `ENCRYPTION_SETUP.md` | Complete guide | 600+ lines |
| `.gitignore` | Updated with .encryption_key | - |

### 🔧 Modified Files

| File | Changes | Impact |
|------|---------|--------|
| `main.py` | Added encryption loading | Loads .env.encrypted on startup |

### 📄 Generated Files (After Running Script)

| File | Purpose | Gitignore |
|------|---------|-----------|
| `.encryption_key` | Your decryption key | ✓ YES! |
| `.env.encrypted` | Encrypted credentials | ✗ Safe to commit |

---

## Security Improvements

### Before (Vulnerable)
```
❌ .env contains plain text: ZERODHA_API_KEY=<your_api_key>
❌ If .env leaked in git, credentials are exposed
❌ If someone gets repo access, they get all credentials
❌ No encryption at rest
```

### After (Secure)
```
✓ .env.encrypted contains: ZERODHA_API_KEY=gAAAAABl2FkH7v8QPpX9...
✓ .env.encrypted useless without .encryption_key
✓ .encryption_key in .gitignore (NEVER committed)
✓ Credentials encrypted with 256-bit AES
✓ HMAC protection against tampering
✓ Even if repo leaked, credentials stay safe
```

---

## Verification Steps

### ✅ Encryption Working

After running `encrypt_credentials.py`:

```bash
# 1. Check files were created
ls -la .encryption_key .env.encrypted

# 2. Verify .encryption_key is in .gitignore
grep ".encryption_key" .gitignore  # Should show: .encryption_key

# 3. Start app (should see encrypted credentials loaded)
python main.py
# Look for: ✓ Loaded encrypted credentials from .env.encrypted

# 4. Test API works
curl http://localhost:5000/api/info
# Should return portfolio data (proves credentials work!)
```

---

## Common Tasks

### Task 1: Initial Setup
```bash
python encrypt_credentials.py
python main.py
rm .env
```

### Task 2: Deploy to Production
```bash
# 1. Build server runs encryption
python encrypt_credentials.py

# 2. Commit encrypted version
git add .env.encrypted
git commit -m "Add encrypted credentials"

# 3. Deploy .env.encrypted to all servers
# (via git, safe to commit)

# 4. Separately deploy .encryption_key
# (via secrets manager, NEVER via git!)

# 5. App decrypts automatically
python main.py  # Works!
```

### Task 3: Rotate Credentials
```bash
# 1. Update credentials in Zerodha console

# 2. Update .env with new values
echo "ZERODHA_API_KEY=new_key_here" > .env

# 3. Re-encrypt
python encrypt_credentials.py

# 4. Deploy new .env.encrypted
```

### Task 4: Reset Encryption (Lost Key)
```bash
# If you lost .encryption_key:

# 1. Delete old encrypted file
rm .env.encrypted

# 2. Regenerate key
python encrypt_credentials.py  # Creates new .encryption_key

# Note: Old .env.encrypted is now unrecoverable
# This is why backups are important!
```

---

## Security Checklist

Before going to production:

- [ ] Run `python encrypt_credentials.py`
- [ ] Verify `.encryption_key` created
- [ ] Verify `.env.encrypted` created
- [ ] Add `.encryption_key` to `.gitignore`
- [ ] Test: `python main.py` starts successfully
- [ ] Test: API endpoints work (proves decryption works)
- [ ] Delete `.env` (no longer needed)
- [ ] Backup `.encryption_key` to secure location
- [ ] (Optional) Verify `.env.encrypted` can be committed safely
- [ ] Deploy to production

---

## Troubleshooting

### ❌ Error: "ModuleNotFoundError: No module named 'cryptography'"
```bash
pip install cryptography==41.0.0
```

### ❌ Error: ".encryption_key not found"
```bash
# Re-generate by running encryption again
python encrypt_credentials.py
```

### ❌ Error: "Failed to decrypt value"
```bash
# Possible causes:
# 1. Wrong .encryption_key
# 2. .env.encrypted corrupted
# 3. File transferred incorrectly

# Solution: Regenerate
python encrypt_credentials.py
```

### ❌ Error: "KeyError: 'ZERODHA_API_KEY'"
```bash
# Means credentials not loaded properly
# Check logs for:
# ✓ Loaded encrypted credentials from .env.encrypted
# OR
# ℹ Loaded plain text credentials from .env

# If plain text fallback:
# 1. Verify .env exists and readable
# 2. Verify .env has correct format: KEY=VALUE
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────┐
│ User starts app: python main.py                    │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ main.py calls load_environment()                    │
└─────────────────────────────────────────────────────┘
                        ↓
              ┌─────────┴─────────┐
              ↓                   ↓
    ┌──────────────────┐  ┌──────────────────┐
    │ .env.encrypted?  │  │ .env exists?     │
    │ YES ✓            │  │ NO (good!)       │
    └──────────────────┘  └──────────────────┘
              ↓
    ┌──────────────────┐
    │ Load .env.encrypted
    │ Read .encryption_key
    │ Decrypt all values
    │ Populate os.environ
    └──────────────────┘
              ↓
    ┌──────────────────┐
    │ API credentials
    │ available in
    │ os.environ
    └──────────────────┘
              ↓
    ┌──────────────────┐
    │ App fully
    │ functional!
    │ (Encrypted)
    └──────────────────┘
```

---

## Key Benefits

| Feature | Before | After |
|---------|--------|-------|
| Credentials at Rest | 🔴 Plain Text | 🟢 Encrypted |
| Git Safety | 🔴 High Risk | 🟢 Safe |
| Breach Impact | 🔴 Total | 🟢 Minimal |
| Setup Time | 🟢 0 min | 🟢 2 min |
| Decryption | 🟢 None | 🟢 Automatic |
| Code Changes | 🟢 None | 🟢 Minimal |

---

## Next Steps

1. **Install cryptography:**
   ```bash
   pip install cryptography
   ```

2. **Run encryption setup:**
   ```bash
   python encrypt_credentials.py
   ```

3. **Start your app:**
   ```bash
   python main.py
   ```

4. **Verify it works:**
   ```bash
   curl http://localhost:5000/api/info
   ```

---

## Support

For detailed information, see: `ENCRYPTION_SETUP.md`

**Status: ✅ Encryption Ready to Use!**
