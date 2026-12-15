#!/usr/bin/env python
"""
Credential Encryption Setup Script
Run this ONCE to encrypt your plain text credentials
Usage: python encrypt_credentials.py
"""

import os
import sys
from pathlib import Path

# Add project to path
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.encryption import CredentialEncryption


def main():
    print("\n" + "=" * 70)
    print("Zerodha Trading Agent - Credential Encryption Setup")
    print("=" * 70)
    
    # Check if .env exists
    if not os.path.exists('.env'):
        print("\n❌ Error: .env file not found!")
        print("Please create .env with your credentials first.")
        print("\nExample .env format:")
        print("  ZERODHA_API_KEY=your_key_here")
        print("  ZERODHA_API_SECRET=your_secret_here")
        print("  ZERODHA_USERNAME=your_username")
        print("  ZERODHA_PASSWORD=your_password")
        sys.exit(1)
    
    # Read plain text credentials
    print("\nReading credentials from .env...")
    credentials = {}
    with open('.env', 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            key, _, value = line.partition('=')
            if value and not value.startswith('ENC:'):
                credentials[key] = value
    
    if not credentials:
        print("\n❌ No unencrypted credentials found in .env")
        print("All credentials appear to be encrypted already.")
        sys.exit(0)
    
    print(f"\n✓ Found {len(credentials)} unencrypted credentials:")
    for key in credentials.keys():
        # Mask the value for security
        print(f"    • {key}")
    
    # Confirmation
    response = input("\nProceed with encryption? (yes/no): ").lower().strip()
    if response != 'yes':
        print("Cancelled.")
        sys.exit(0)
    
    # Initialize encryption
    print("\n[1/4] Initializing encryption system...")
    try:
        encryptor = CredentialEncryption()
        print("      ✓ Encryption system ready")
    except Exception as e:
        print(f"      ❌ Error: {str(e)}")
        sys.exit(1)
    
    # Encrypt credentials
    print("[2/4] Encrypting credentials...")
    try:
        encrypted = encryptor.encrypt_credentials(credentials)
        print(f"      ✓ Encrypted {len(encrypted)} credentials")
    except Exception as e:
        print(f"      ❌ Error: {str(e)}")
        sys.exit(1)
    
    # Save encrypted version
    print("[3/4] Saving encrypted credentials to .env.encrypted...")
    try:
        encryptor.save_encrypted_env(encrypted)
        print("      ✓ Saved encrypted credentials")
    except Exception as e:
        print(f"      ❌ Error: {str(e)}")
        sys.exit(1)
    
    # Verify encryption key
    print("[4/4] Verifying encryption key...")
    if os.path.exists('.encryption_key'):
        key_size = os.path.getsize('.encryption_key')
        print(f"      ✓ Encryption key created ({key_size} bytes)")
    else:
        print("      ❌ Error: Encryption key not created")
        sys.exit(1)
    
    # Success summary
    print("\n" + "=" * 70)
    print("✓ ENCRYPTION SETUP COMPLETE!")
    print("=" * 70)
    
    print("\n📁 Files created:")
    print("   • .encryption_key       (your encryption key - KEEP SAFE!)")
    print("   • .env.encrypted        (encrypted credentials)")
    
    print("\n⚠️  IMPORTANT SECURITY STEPS:")
    print("   1. Add .encryption_key to .gitignore (CRITICAL!)")
    print("   2. Store .encryption_key in a secure location (backup)")
    print("   3. Delete .env after verifying .env.encrypted works")
    print("   4. Never commit .encryption_key to version control!")
    print("   5. Never share .encryption_key or .env.encrypted together")
    
    print("\n📋 Next steps:")
    print("   1. Update main.py to use CredentialEncryption")
    print("   2. Test the app with: python main.py")
    print("   3. Verify all features work correctly")
    print("   4. Delete .env (you have .env.encrypted now)")
    
    print("\n🔒 Your credentials are now encrypted!")
    print("   Encryption method: Fernet (symmetric)")
    print("   Key size: 256-bit")
    print()


if __name__ == '__main__':
    main()
