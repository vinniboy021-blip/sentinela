"""Investigation-scoped correlation, evidence, reporting and defensive intelligence.

Split into sub-routers by concern (correlations+graph, evidence, reports, AI
analysis, threat indicators) sharing common helpers in `_shared.py`. The combined
`router` below preserves the single mount point `app.main` expects.
"""

from fastapi import APIRouter

from . import ai_analysis, correlations, evidence, indicators, reports

router = APIRouter(tags=["intelligence"])
router.include_router(correlations.router)
router.include_router(evidence.router)
router.include_router(reports.router)
router.include_router(ai_analysis.router)
router.include_router(indicators.router)
