"""Password hashing that is strong but fast enough for the free Render tier (0.1 CPU).

Django 5.2's default, PBKDF2 with 1,000,000 rounds, takes about 1.3 s of a full CPU, so around ten seconds on 0.1 CPU:
every login was slow and a classroom logging in together queued behind each other. Argon2id with 12 MiB and 3 passes is
one of the settings OWASP lists as equivalent, and takes a few hundred milliseconds there. Hashes made before the change
are still accepted and are replaced by an Argon2 one the next time that person signs in.
"""

from django.contrib.auth.hashers import Argon2PasswordHasher


class FastArgon2PasswordHasher(Argon2PasswordHasher):
    time_cost = 3
    memory_cost = 12288  # KiB
    parallelism = 1
