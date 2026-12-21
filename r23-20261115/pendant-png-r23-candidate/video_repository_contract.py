"""Repository seam only. This file imports no SQL or A08 backend implementation."""
from dataclasses import dataclass
from typing import Callable, Protocol

@dataclass(frozen=True)
class PairPrincipal:
    account: str
    device: str

@dataclass(frozen=True)
class ViewerContext:
    principal: PairPrincipal
    session_binding: str

class PairingRepository(Protocol):
    repository_kind: str
    durability_accepted: bool
    epoch: str

    def execute(self, owner: str, request_id: str, body_sha256: str,
                action: Callable[[], tuple[int, dict]]) -> tuple[int, dict, bool]:
        """Atomically consume/create/change + original receipt; reject body conflicts."""
        ...

    def query_request(self, owner: str, request_id: str): ...
    def make_invite(self, token_hash: str, creator: PairPrincipal,
                    target: PairPrincipal, expires: int, policy: dict): ...
    def accept(self, token_hash: str, target: PairPrincipal, now: int,
               pair_id: str, eligible, policy_current): ...
    def get_pair(self, pair_id: str): ...
    def list_pairs(self): ...
    def select(self, pair_id: str, principal: PairPrincipal, choice: str): ...
    def revoke(self, pair_id: str, principal: PairPrincipal): ...
    def put_link(self, token_hash: str, pair_id: str, principal: PairPrincipal,
                 session_binding: str, expires: int, pair_revision: int): ...
    def get_link(self, token_hash: str): ...
