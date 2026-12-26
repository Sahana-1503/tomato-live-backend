from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)


# Test password hashing
password = "test123"

hashed = hash_password(password)

print("Password hashing test:")
print("Original:", password)
print("Hash:", hashed)

print(
    "Correct password:",
    verify_password(password, hashed)
)

print(
    "Wrong password:",
    verify_password("wrong123", hashed)
)


# Test JWT creation
token = create_access_token(
    user_id=1,
    role="customer"
)

print("\nJWT token:")
print(token)


# Test JWT verification
decoded = decode_access_token(token)

print("\nDecoded token:")
print(decoded)