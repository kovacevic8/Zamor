"""Server-side provider integrations (WHOOP; Garmin from J3): docs/INTEGRATIONS.md.

Adapters (`whoop`) speak the provider's HTTP API through `http.ProviderHttpClient` and return
normalized items; they never touch the database. `app.services.connections` owns tokens,
connections, storage and every rule about them.
"""
