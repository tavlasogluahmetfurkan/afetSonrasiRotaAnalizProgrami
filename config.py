"""Global constants for the application."""

DEFAULT_LOCATION = "Moda, Kadikoy"
WINDOW_TITLE = "Afet Rota Optimizasyon Sistemi"
WINDOW_SIZE = (1280, 800)

# Average travel speeds used to compare driving with walking.
CAR_SPEED_KMH = 30.0
WALK_SPEED_KMH = 5.0
# Emergency vehicles may enter a one-way road from the wrong end, but only slowly.
WRONG_WAY_SPEED_KMH = 10.0

DAMAGE_RADIUS_M = 50.0  # circle added by one click
RANDOM_DAMAGE_COUNT = 10  # random spots of each kind, heavy and light
MAX_SITES = 10  # rescue sites in one trip; Held-Karp grows as 2^n
