"""
Encryption utility for sensitive credentials and API keys
Uses Fernet (symmetric encryption) from cryptography library
"""

import os
import logging
from cryptography.fernet import Fernet
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class CredentialEncryption:
    """Handles encryption/decryption of sensitive credentials"""
    
    # Key is stored separately from .env for security
    ENCRYPTION_KEY_FILE = '.encryption_key'
    ENCRYPTED_ENV_FILE = '.env.encrypted'
    
    def __init__(self):
        """Initialize encryption system"""
        self.key = self._get_or_create_key()
        self.cipher = Fernet(self.key)
    
    @staticmethod
    def _get_or_create_key() -> bytes:
        """
        Get encryption key or create new one
        Key is stored in .encryption_key file (ADD THIS TO .gitignore!)
        """
        if os.path.exists(CredentialEncryption.ENCRYPTION_KEY_FILE):
            with open(CredentialEncryption.ENCRYPTION_KEY_FILE, 'rb') as f:
                key = f.read()
                logger.info("Loaded encryption key from file")
                return key
        else:
            # Generate new key
            key = Fernet.generate_key()
            with open(CredentialEncryption.ENCRYPTION_KEY_FILE, 'wb') as f:
                f.write(key)
            logger.warning("Generated new encryption key - store .encryption_key safely!")
            logger.warning("Add .encryption_key to .gitignore")
            return key
    
    def encrypt_value(self, value: str) -> str:
        """
        Encrypt a single value
        
        Args:
            value: Plain text to encrypt
            
        Returns:
            Encrypted value (base64 encoded)
        """
        try:
            encrypted = self.cipher.encrypt(value.encode())
            return encrypted.decode()
        except Exception as e:
            logger.error(f"Encryption error: {str(e)}")
            raise
    
    def decrypt_value(self, encrypted_value: str) -> str:
        """
        Decrypt a single value
        
        Args:
            encrypted_value: Encrypted value (base64 encoded)
            
        Returns:
            Decrypted plain text
        """
        try:
            decrypted = self.cipher.decrypt(encrypted_value.encode())
            return decrypted.decode()
        except Exception as e:
            logger.error(f"Decryption error: {str(e)}")
            raise
    
    def encrypt_credentials(self, credentials: Dict[str, str]) -> Dict[str, str]:
        """
        Encrypt multiple credentials
        
        Args:
            credentials: Dictionary of credential key-value pairs
            
        Returns:
            Dictionary with encrypted values
        """
        encrypted = {}
        for key, value in credentials.items():
            if value:  # Only encrypt non-empty values
                encrypted[key] = self.encrypt_value(value)
                logger.debug(f"Encrypted {key}")
            else:
                encrypted[key] = ""
        return encrypted
    
    def decrypt_credentials(self, encrypted_credentials: Dict[str, str]) -> Dict[str, str]:
        """
        Decrypt multiple credentials
        
        Args:
            encrypted_credentials: Dictionary of encrypted values
            
        Returns:
            Dictionary with decrypted plain text values
        """
        decrypted = {}
        for key, value in encrypted_credentials.items():
            if value:  # Only decrypt non-empty values
                try:
                    decrypted[key] = self.decrypt_value(value)
                    logger.debug(f"Decrypted {key}")
                except Exception as e:
                    logger.error(f"Failed to decrypt {key}: {str(e)}")
                    decrypted[key] = ""
            else:
                decrypted[key] = ""
        return decrypted
    
    def save_encrypted_env(self, encrypted_data: Dict[str, str]) -> bool:
        """
        Save encrypted environment variables to .env.encrypted
        
        Args:
            encrypted_data: Dictionary with encrypted values
            
        Returns:
            True if successful
        """
        try:
            lines = []
            for key, value in encrypted_data.items():
                if value:
                    lines.append(f"{key}=ENC:{value}\n")
                else:
                    lines.append(f"{key}=\n")
            
            with open(self.ENCRYPTED_ENV_FILE, 'w') as f:
                f.writelines(lines)
            
            logger.info(f"Saved encrypted credentials to {self.ENCRYPTED_ENV_FILE}")
            return True
        except Exception as e:
            logger.error(f"Failed to save encrypted env: {str(e)}")
            return False
    
    def load_encrypted_env(self) -> Optional[Dict[str, str]]:
        """
        Load and decrypt environment variables from .env.encrypted
        
        Returns:
            Dictionary with decrypted values or None if file not found
        """
        try:
            if not os.path.exists(self.ENCRYPTED_ENV_FILE):
                logger.warning(f"{self.ENCRYPTED_ENV_FILE} not found")
                return None
            
            encrypted_data = {}
            with open(self.ENCRYPTED_ENV_FILE, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    
                    key, _, value = line.partition('=')
                    
                    # Check if value is encrypted (starts with ENC:)
                    if value.startswith('ENC:'):
                        encrypted_data[key] = value[4:]  # Remove 'ENC:' prefix
                    else:
                        encrypted_data[key] = value
            
            # Decrypt the data
            decrypted = self.decrypt_credentials(encrypted_data)
            logger.info(f"Loaded and decrypted {len(decrypted)} credentials")
            return decrypted
        except Exception as e:
            logger.error(f"Failed to load encrypted env: {str(e)}")
            return None


def create_encryption_setup_script():
    """
    Create a standalone script for initial credential encryption
    This helps users encrypt their credentials before running the app
    """
    script = '''#!/usr/bin/env python
"""
Credential Encryption Setup Script
Run this once to encrypt your credentials
"""

import os
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from src.utils.encryption import CredentialEncryption


def main():
    print("=" * 60)
    print("Zerodha Trading Agent - Credential Encryption Setup")
    print("=" * 60)
    
    # Load plain text credentials from .env
    if not os.path.exists('.env'):
        print("\\n❌ Error: .env file not found!")
        print("Please create .env with your credentials first.")
        sys.exit(1)
    
    # Read plain text credentials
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
        print("\\n❌ No unencrypted credentials found in .env")
        sys.exit(1)
    
    print(f"\\nFound {len(credentials)} credentials to encrypt:")
    for key in credentials.keys():
        print(f"  • {key}")
    
    # Initialize encryption
    print("\\nInitializing encryption...")
    encryptor = CredentialEncryption()
    
    # Encrypt credentials
    print("Encrypting credentials...")
    encrypted = encryptor.encrypt_credentials(credentials)
    
    # Save encrypted version
    print("Saving encrypted credentials...")
    encryptor.save_encrypted_env(encrypted)
    
    print("\\n" + "=" * 60)
    print("✓ Encryption Setup Complete!")
    print("=" * 60)
    print(f"\\n✓ Created .encryption_key (KEEP THIS SAFE!)")
    print(f"✓ Created .env.encrypted (with encrypted credentials)")
    print(f"\\nNext steps:")
    print(f"  1. Add .encryption_key to .gitignore")
    print(f"  2. Configure your app to use .env.encrypted")
    print(f"  3. Delete .env once you verify encrypted version works")
    print(f"  4. Never commit .encryption_key to git!")
    print()


if __name__ == '__main__':
    main()
'''
    
    return script


__all__ = ['CredentialEncryption']
