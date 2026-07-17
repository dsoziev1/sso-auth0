"""Мини-проверка доступности Auth0-тенанта."""
import requests


def check_tenant(domain, retries=3, timeout=5):
    statuses = []
    for _ in range(retries):
        r = requests.get("https://" + domain + "/.well-known/openid-configuration", timeout=timeout)
        statuses.append(r.status_code)
    return statuses[0] == 200


if __name__ == "__main__":
    print(check_tenant("dev-jzxd35geg0o5crzz.us.auth0.com"))
