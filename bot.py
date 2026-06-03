#!/usr/bin/env python3
"""
DAC Inception Testnet - Auto Bot (Multi-Account from .env)
Chain: DAC Testnet (Chain ID 21894)
RPC: https://rpctest.dachain.tech

Support multi-wallet langsung dari .env:
  PRIVATE_KEY_1=0x...
  PRIVATE_KEY_2=0x...
  PRIVATE_KEY_3=0x...
  dst.

Juga tetap support single wallet:
  PRIVATE_KEY=0x...
"""

import os
import requests
import json
import time
import sys
from pathlib import Path
from web3 import Web3
from dotenv import load_dotenv

# Load .env
load_dotenv(Path(__file__).parent / ".env")

# Config
RPC_URL = "https://rpctest.dachain.tech"
BASE_URL = "https://inception.dachain.io"
EXPLORER = "https://exptest.dachain.tech"
CHAIN_ID = 21894

# Contracts
QE_EXCHANGE = "0x3691A78bE270dB1f3b1a86177A8f23F89A8Cef24"
RANK_BADGE = "0xB36ab4c2Bd6aCfC36e9D6c53F39F4301901Bd647"

# Referral
REFERRAL_CODE = os.environ.get("REFERRAL_CODE", "")

# Delays
WALLET_DELAY = int(os.environ.get("WALLET_DELAY", "5"))
TASK_DELAY = int(os.environ.get("TASK_DELAY", "2"))


def load_wallets() -> list[dict]:
    """Load semua private keys dari .env"""
    wallets = []

    # Metode 1: PRIVATE_KEY_N (numbered)
    i = 1
    while True:
        key = os.environ.get(f"PRIVATE_KEY_{i}", "").strip()
        if not key:
            break
        wallets.append({"id": i, "key": key})
        i += 1

    # Metode 2: PRIVATE_KEY (single, backward compatible)
    if not wallets:
        single = os.environ.get("PRIVATE_KEY", "").strip()
        if single:
            wallets.append({"id": 1, "key": single})

    # Metode 3: PRIVATE_KEYS (comma-separated)
    if not wallets:
        multi = os.environ.get("PRIVATE_KEYS", "").strip()
        if multi:
            for i, key in enumerate(multi.split(","), 1):
                key = key.strip()
                if key:
                    wallets.append({"id": i, "key": key})

    # Validasi
    valid = []
    for w in wallets:
        key = w["key"]
        if not key.startswith("0x"):
            key = "0x" + key
            w["key"] = key
        if len(key) == 66:  # 0x + 64 hex chars
            valid.append(w)
        else:
            print(f"[!] Wallet #{w['id']}: invalid key length ({len(key)}), skip")

    return valid


def get_proxy(index: int) -> dict | None:
    """Get proxy untuk wallet ke-index (1-based)"""
    proxy = os.environ.get(f"PROXY_{index}", "").strip()
    if proxy:
        return {"http": proxy, "https": proxy}
    return None


class DACBot:
    """Bot instance untuk satu wallet"""

    def __init__(self, wallet_id: int, private_key: str, proxy: dict = None):
        self.wallet_id = wallet_id
        self.private_key = private_key
        self.proxy = proxy

        # Web3
        from web3 import Web3 as _Web3
        if proxy:
            from requests import Session
            session = Session()
            session.proxies = proxy
            provider = _Web3.HTTPProvider(RPC_URL, session=session)
            self.w3 = _Web3(provider)
        else:
            self.w3 = _Web3(_Web3.HTTPProvider(RPC_URL))

        self.account = self.w3.eth.account.from_key(private_key)
        self.wallet = self.account.address

        # HTTP session
        self.s = requests.Session()
        self.s.headers.update({
            "Accept": "application/json, text/plain, */*",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36",
        })
        if proxy:
            self.s.proxies = proxy

    def log(self, msg):
        print(f"[Wallet #{self.wallet_id}][{self.wallet[:10]}...] {msg}")

    def get_csrf(self):
        r = self.s.get(f"{BASE_URL}/csrf/")
        csrf = self.s.cookies.get("csrftoken", "")
        if csrf:
            self.s.headers["X-CSRFToken"] = csrf
        self.log(f"CSRF: {csrf[:20]}..." if csrf else "[!] No CSRF token")
        return csrf

    def api_post(self, path, data=None):
        r = self.s.post(f"{BASE_URL}{path}", json=data, headers={"Content-Type": "application/json"})
        return r

    def api_get(self, path):
        return self.s.get(f"{BASE_URL}{path}")

    def login(self):
        self.log(f"Logging in...")
        r = self.api_post("/api/auth/wallet/", {"wallet_address": self.wallet})
        self.log(f"Auth: {r.status_code} {r.text[:200]}")
        return r.status_code == 200

    def get_profile(self):
        r = self.api_get("/api/inception/profile/")
        if r.status_code == 200:
            data = r.json()
            self.log(f"QE: {data.get('qe_balance', 0)} | Level: {data.get('level', 0)} | Streak: {data.get('streak_days', 0)}")
            return data
        self.log(f"[!] Profile failed: {r.status_code}")
        return None

    def claim_faucet(self):
        self.log("Claiming faucet...")
        r = self.api_post("/api/inception/faucet/")
        if r.status_code == 200:
            data = r.json()
            dispense_id = data.get("dispense_id")
            self.log(f"Faucet claimed! id: {dispense_id}")
            if dispense_id:
                for _ in range(10):
                    time.sleep(3)
                    sr = self.api_get(f"/api/inception/faucet/status/{dispense_id}/")
                    if sr.status_code == 200:
                        st = sr.json()
                        if st.get("status") == "success":
                            self.log("DACC received!")
                            return True
                        elif st.get("status") == "failed":
                            self.log(f"[!] Faucet failed: {st.get('error')}")
                            return False
                self.log("Faucet pending (will arrive later)")
            return True
        self.log(f"[!] Faucet: {r.status_code} {r.text[:200]}")
        return False

    def sync_chain(self):
        self.log("Syncing chain...")
        r = self.api_post("/api/inception/sync/")
        self.log(f"Sync: {r.status_code}")
        return r.status_code == 200

    def claim_badge(self):
        self.log("Claiming badge...")
        r = self.api_post("/api/inception/claim-badge/")
        self.log(f"Badge: {r.status_code}")
        return r.status_code == 200

    def visit_explorer(self):
        self.log("Visiting explorer...")
        r = self.api_post("/api/inception/visit/explorer/")
        self.log(f"Explorer: {r.status_code}")
        return r.status_code == 200

    def open_crate(self):
        self.log("Opening crate...")
        r = self.api_post("/api/inception/crate/open/")
        if r.status_code == 200:
            data = r.json()
            self.log(f"Crate reward: {data.get('reward', {})}")
            return True
        self.log(f"[!] Crate: {r.status_code}")
        return False

    def get_nonce(self):
        return self.w3.eth.get_transaction_count(self.wallet, 'pending')

    def wait_tx(self, tx_hash, label="TX"):
        for attempt in range(3):
            try:
                receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=90)
                self.log(f"{label} confirmed! Block: {receipt['blockNumber']}")
                return receipt
            except Exception as e:
                if attempt < 2:
                    self.log(f"Retry waiting ({attempt+1})...")
                    time.sleep(5)
                else:
                    self.log(f"[!] {label} receipt timeout")
                    return None

    def burn_for_qe(self, amount_dacc):
        self.log(f"Burning {amount_dacc} DACC for QE...")
        contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(QE_EXCHANGE),
            abi=[{"inputs": [], "name": "burnForQE", "outputs": [], "stateMutability": "payable", "type": "function"}]
        )
        try:
            nonce = self.get_nonce()
            gas_price = self.w3.eth.gas_price
            tx = contract.functions.burnForQE().build_transaction({
                'from': self.wallet,
                'value': self.w3.to_wei(amount_dacc, 'ether'),
                'gas': 150000,
                'gasPrice': int(gas_price * 1.2),
                'nonce': nonce,
                'chainId': CHAIN_ID,
            })
            signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            self.log(f"Burn TX: {tx_hash.hex()}")
            receipt = self.wait_tx(tx_hash, "Burn")
            if receipt:
                r = self.api_post("/api/inception/exchange/confirm-burn/", {"tx_hash": tx_hash.hex()})
                self.log(f"Backend confirm burn: {r.status_code}")
            return True
        except Exception as e:
            self.log(f"[!] Burn failed: {e}")
            return False

    def stake_dacc(self, amount_dacc):
        self.log(f"Staking {amount_dacc} DACC...")
        contract = self.w3.eth.contract(
            address=Web3.to_checksum_address(QE_EXCHANGE),
            abi=[{"inputs": [], "name": "stake", "outputs": [], "stateMutability": "payable", "type": "function"}]
        )
        try:
            nonce = self.get_nonce()
            gas_price = self.w3.eth.gas_price
            tx = contract.functions.stake().build_transaction({
                'from': self.wallet,
                'value': self.w3.to_wei(amount_dacc, 'ether'),
                'gas': 150000,
                'gasPrice': int(gas_price * 1.2),
                'nonce': nonce,
                'chainId': CHAIN_ID,
            })
            signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            self.log(f"Stake TX: {tx_hash.hex()}")
            receipt = self.wait_tx(tx_hash, "Stake")
            if receipt:
                r = self.api_post("/api/inception/exchange/confirm-stake/", {"tx_hash": tx_hash.hex()})
                self.log(f"Backend confirm stake: {r.status_code}")
            return True
        except Exception as e:
            self.log(f"[!] Stake failed: {e}")
            return False

    def send_dacc(self, to_address, amount):
        self.log(f"Sending {amount} DACC to {to_address[:12]}...")
        try:
            nonce = self.get_nonce()
            gas_price = self.w3.eth.gas_price
            tx = {
                'from': self.wallet,
                'to': Web3.to_checksum_address(to_address),
                'value': self.w3.to_wei(amount, 'ether'),
                'gas': 21000,
                'gasPrice': int(gas_price * 1.2),
                'nonce': nonce,
                'chainId': CHAIN_ID,
            }
            signed = self.w3.eth.account.sign_transaction(tx, self.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            receipt = self.wait_tx(tx_hash, "Send")
            self.log(f"Sent! TX: {tx_hash.hex()}")
            return True
        except Exception as e:
            self.log(f"[!] Send failed: {e}")
            return False

    def get_balance(self):
        bal = self.w3.eth.get_balance(self.wallet)
        dacc = self.w3.from_wei(bal, 'ether')
        self.log(f"Balance: {dacc} DACC")
        return float(dacc)

    def run(self):
        """Jalankan semua tasks untuk wallet ini"""
        self.log("=" * 50)
        self.log(f"Starting tasks for {self.wallet}")
        self.log("=" * 50)

        # 1. CSRF
        self.get_csrf()

        # 2. Login
        if not self.login():
            self.log("[!] Login failed, skipping")
            return False

        # 3. Balance
        self.get_balance()

        # 4. Profile
        self.get_profile()

        # 5. Badge
        self.claim_badge()
        time.sleep(TASK_DELAY)

        # 6. Faucet
        self.claim_faucet()
        time.sleep(TASK_DELAY)

        # 7. Sync
        self.sync_chain()
        time.sleep(TASK_DELAY)

        # 8. Explorer
        self.visit_explorer()
        time.sleep(TASK_DELAY)

        # 9. Crates (5x)
        for _ in range(5):
            if not self.open_crate():
                break
            time.sleep(TASK_DELAY)

        # 10. On-chain tasks
        bal = self.get_balance()
        if bal > 2:
            self.burn_for_qe(1.0)
            time.sleep(10)
            self.stake_dacc(1.0)
            time.sleep(10)
            self.send_dacc(self.wallet, 0.001)
            time.sleep(5)

        # 11. Recover burns
        self.log("Triggering burn recovery...")
        r = self.api_post("/api/inception/exchange/recover-burns/")
        self.log(f"Recover: {r.status_code}")

        # 12. Final sync
        self.sync_chain()

        # 13. Final profile
        self.get_profile()

        self.log("All tasks completed!")
        return True


def run_all():
    print("=" * 60)
    print("  DAC Inception Testnet - Multi-Account Bot")
    print("  Chain: DAC Testnet (ID 21894)")
    print("=" * 60)

    wallets = load_wallets()

    if not wallets:
        print("[!] No wallets found in .env!")
        print("    Add PRIVATE_KEY_1=0x... atau PRIVATE_KEY=0x...")
        sys.exit(1)

    print(f"\n[+] Loaded {len(wallets)} wallet(s):")
    for w in wallets:
        acct = Web3().eth.account.from_key(w["key"])
        print(f"    #{w['id']}: {acct.address}")

    print(f"\n[+] Wallet delay: {WALLET_DELAY}s")
    print(f"[+] Task delay: {TASK_DELAY}s")
    print(f"[+] Referral: {REFERRAL_CODE or 'N/A'}")
    print()

    success = 0
    failed = 0

    for i, w in enumerate(wallets):
        proxy = get_proxy(w["id"])
        proxy_str = f" (proxy: {list(proxy.values())[0][:30]}...)" if proxy else ""

        print(f"\n{'=' * 60}")
        print(f"  Wallet {w['id']}/{len(wallets)}{proxy_str}")
        print(f"{'=' * 60}")

        try:
            bot = DACBot(w["id"], w["key"], proxy)
            if bot.run():
                success += 1
            else:
                failed += 1
        except Exception as e:
            print(f"[!] Wallet #{w['id']} error: {e}")
            failed += 1

        # Delay antar wallet
        if i < len(wallets) - 1:
            print(f"\n[*] Waiting {WALLET_DELAY}s before next wallet...")
            time.sleep(WALLET_DELAY)

    # Summary
    print(f"\n{'=' * 60}")
    print(f"  SUMMARY")
    print(f"{'=' * 60}")
    print(f"  Total wallets: {len(wallets)}")
    print(f"  Success: {success}")
    print(f"  Failed: {failed}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    run_all()
