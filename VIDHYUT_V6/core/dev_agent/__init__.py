"""VIDHYUT Dev Agent - writes / scans / fixes code in many languages, safely.

Flow of every change:  validate -> (approval if needed) -> backup -> write -> syntax check -> tests -> git commit
and on any failure: automatic rollback from the backup.  Pure-Python core (no Qt) so it is unit-testable.
"""
