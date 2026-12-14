from .router import GMCPRouter

gmcp_router = GMCPRouter()
"""Istanza unica condivisa da tutti i moduli `*_routes.py`: registrano le loro
route qui invece di crearsi ciascuno un proprio `GMCPRouter`, altrimenti le
route restano invisibili tra un modulo e l'altro."""
