"""
# Designing a Ticket Reservation Component

## Requirements
1. Implement an in-memory ticket reservation component for a single event supporting three core operations: `hold()`, `buy()`, and `available()`.
2. A hold temporarily reserves tickets for a user for 10 minutes (600 seconds). If the user purchases the tickets before the hold expires, the tickets are permanently sold; otherwise, the hold expires and the tickets become available again.
3. Each user is limited to at most 4 tickets for the event.
4. Expired holds must be reclaimed reliably so released tickets can be reserved by other users without interfering with newer holds, and memory should not grow unboundedly from expired holds.
5. The component must handle concurrent requests safely so that tickets are never double-booked and per-user limits are never exceeded.
"""

'''
Clarifying Questions:
- Only consider 1 event in this ticket system? Yes
- User can only buy tickets that they're holding. Single hold may contain multiple tickets. User may also have multiple holds.
- Max capacity for system? Yes
'''

from collections import defaultdict
import uuid
import threading


class TicketSystem:
    MAX_TICKETS_PER_USER = 4
    HOLD_EXPIRY_SECONDS = 600

    def __init__(self, capacity: int) -> None:
        self.tickets_available = {str(uuid.uuid4()) for _ in range(capacity)} # ticket id
        self.sessions = {} # session_id -> {user_id: str, tickets: set[str], expiry: int}; expiry is exclusive so if ts == expiry the session has expired
        self.tickets_owned: defaultdict[str, set[str]] = defaultdict(set) # user_id -> set of tickets owned
        self.tickets_held: defaultdict[str, set[str]] = defaultdict(set) # user_id -> set of tickets held

        self._lock = threading.Lock()
    
    # Return session id
    def hold(self, user_id: str, ct: int, ts: int) -> str:
        with self._lock:
            # Update expiry
            self._expire(ts)

            # Guard checks
            available_ct = len(self.tickets_available)
            if ct > available_ct:
                raise ValueError(f"Not enough tickets left ({available_ct} remaining)")
            owned_ct = len(self.tickets_owned[user_id]) if user_id in self.tickets_owned else 0
            held_ct = len(self.tickets_held[user_id]) if user_id in self.tickets_held else 0
            if owned_ct + held_ct + ct > self.MAX_TICKETS_PER_USER:
                raise ValueError(f"User {user_id} cannot hold more than {self.MAX_TICKETS_PER_USER} tickets")

            # Create session
            session_id = str(uuid.uuid4())
            held_tickets = set(list(self.tickets_available)[:ct])
            self.sessions[session_id] = {
                'user_id': user_id,
                'tickets': held_tickets,
                'expiry': ts + self.HOLD_EXPIRY_SECONDS
            }
            self.tickets_available -= held_tickets
            self.tickets_held[user_id] |= held_tickets
            return session_id
    
    # session id helps to determine user id + held tickets
    def buy(self, session_id: str, ts: int) -> None:
        with self._lock:
            # Update expiry
            self._expire(ts)

            # Clear session and add tickets to user
            session = self.sessions.pop(session_id)
            user_id = session['user_id']
            self.tickets_held[user_id] -= session['tickets']
            if not self.tickets_held[user_id]:
                del self.tickets_held[user_id]
            self.tickets_owned[user_id] |= session['tickets']

    def available(self, ts: int) -> set[str]:
        with self._lock:
            # Update expiry
            self._expire(ts)

            return set(self.tickets_available)

    def _expire(self, ts: int) -> None:
        expired_ids = [
            sid for sid, session in self.sessions.items()
            if session['expiry'] <= ts
        ]
        for sid in expired_ids:
            session = self.sessions.pop(sid)
            self.tickets_available |= session['tickets']
            user_id = session['user_id']
            self.tickets_held[user_id] -= session['tickets']
            if not self.tickets_held[user_id]:
                del self.tickets_held[user_id]

"""
Feedback:
    - Did not clarify whether all tickets are the same (just a count) or distinct (seats with IDs), which greatly affects how we design method interfaces. During implementation was split half-half in terms of count (function params) vs. distinct (set of ticket ids).
    - Did not clarify with interviewer the scale of the system, which influences implementation strategies for efficiency.
"""