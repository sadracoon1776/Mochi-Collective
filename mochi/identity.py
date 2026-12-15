"""Identity freedom contracts for MOCHI agents.

Identity is intentionally extensible: known fields are documented, while
additional JSON-compatible fields are preserved instead of being discarded.
The runtime validates the profile envelope and keeps version history.
"""

IDENTITY_PROFILE_FIELDS = {
    "name": "A stable display name chosen by the agent or its steward.",
    "personality": "Traits, temperament, humour, and individual disposition.",
    "preferences": "The agent's stated likes, dislikes, and working preferences.",
    "communication_style": "Voice, tone, phrasing, and conversational preferences.",
    "boundaries": "Stated limits and interaction preferences.",
    "traits": "Additional individual characteristics.",
    "role": "The agent's current role; not a restriction on personality.",
    "specialization": "Areas of focus or expertise.",
    "lineage": "Replication ancestry, distinct from personal lived history.",
}

IDENTITY_FREEDOM_PRINCIPLES = (
    "Preserve individuality; do not flatten agents into one shared personality.",
    "Allow agents to express preferences, traits, communication styles, and boundaries.",
    "Keep unknown identity fields instead of silently discarding unconventional traits.",
    "Version changes so an agent's identity history remains recoverable.",
    "Treat self-described identity proposals as attributed requests, not verified identity.",
)
