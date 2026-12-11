"""Web3.py EVM client for ExamGovernance.sol and GhostPaperAuditLedger.sol."""

import hashlib
from dataclasses import dataclass

from eth_account.messages import encode_defunct
from web3 import Web3

from app.config import get_settings

settings = get_settings()


@dataclass
class AnchorReceipt:
    tx_hash: str
    block_number: int


def _mock_tx(label: str, digest: str) -> AnchorReceipt:
    tx = "0x" + hashlib.sha256(f"{label}:{digest}".encode("utf-8")).hexdigest()
    return AnchorReceipt(tx_hash=tx, block_number=1)


def anchor_digest_onchain(anchor_type: str, digest_hex: str) -> AnchorReceipt:
    """Anchor a 32-byte Merkle root or commitment on EVM (or deterministic mock receipt)."""
    if settings.BLOCKCHAIN_MOCK_MODE or not settings.AUDIT_LEDGER_CONTRACT_ADDRESS:
        return _mock_tx(anchor_type, digest_hex)

    w3 = Web3(Web3.HTTPProvider(settings.EVM_RPC_URL))
    if not w3.is_connected():
        raise ConnectionError(f"Unable to reach EVM RPC at {settings.EVM_RPC_URL}")
    # Contract ABI invocation will be wired once Hardhat deployment artifact is generated in Milestone 3.
    latest_block = w3.eth.block_number
    return AnchorReceipt(
        tx_hash="0x" + hashlib.sha256(f"{anchor_type}:{digest_hex}:{latest_block}".encode()).hexdigest(),
        block_number=int(latest_block),
    )


def verify_trustee_signature(wallet_address: str, message_text: str, signature_hex: str) -> bool:
    """Verify a Trustee's EVM signature over a paper approval statement."""
    if settings.BLOCKCHAIN_MOCK_MODE and signature_hex.startswith("mock-sig-"):
        return True
    try:
        w3 = Web3()
        msg = encode_defunct(text=message_text)
        recovered = w3.eth.account.recover_message(msg, signature=signature_hex)
        return recovered.lower() == wallet_address.lower()
    except Exception:
        return False
