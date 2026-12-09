#!/usr/bin/env python3

from cryptography.fernet import Fernet


def get_cipher(key: str) -> Fernet:
    return Fernet(key.encode())


def encrypt_text(key: str, plain_text: str) -> str:
    cipher = get_cipher(key)

    encrypted = cipher.encrypt(plain_text.encode())
    return encrypted.decode()


def decrypt_text(key: str, encrypted_text: str) -> str:
    cipher = get_cipher(key)

    decrypted = cipher.decrypt(encrypted_text.encode())
    return decrypted.decode()


def main():
    print("1) Encrypt")
    print("2) Decrypt")

    choice = input("Choose option (1/2): ").strip()

    key = input("Enter decryption/encryption key: ").strip()

    if choice == "1":
        plain_text = input("Enter text to encrypt: ")

        encrypted = encrypt_text(key, plain_text)

        print("\nEncrypted Text:")
        print(encrypted)

    elif choice == "2":
        encrypted_text = input("Enter encrypted text: ")

        try:
            decrypted = decrypt_text(key, encrypted_text)

            print("\nDecrypted Text:")
            print(decrypted)

        except Exception as e:
            print("\nFailed to decrypt.")
            print(f"Error: {e}")

    else:
        print("Invalid option.")


if __name__ == "__main__":
    main()
