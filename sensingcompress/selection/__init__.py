"""Stage 2: sensor selection algorithms.

Per 立项书 §5.4 the proposal prescribes three plans:
  Plan A : Gumbel-Softmax differentiable selection (recommended main, requires
           trained MST-T reconstruction operator from Module C; deferred to M9+)
  Plan B : GSP-based optimal sampling set (E-/D-optimal on Laplacian eigenvectors;
           Chen et al. 2015; planned next)
  Plan C : submodular greedy baseline (Krause-Singh-Guestrin 2008; this module
           covers Plan C)

References:
  Krause, A., Singh, A., & Guestrin, C. (2008). "Near-optimal sensor placements
    in Gaussian processes". JMLR 9: 235-284.
  Nemhauser, G. L., Wolsey, L. A., & Fisher, M. L. (1978). "An analysis of
    approximations for maximizing submodular set functions—I". Math. Programming
    14: 265-294.
  Chen, S., Varma, R., Sandryhaila, A., & Kovacevic, J. (2015). "Discrete signal
    processing on graphs: Sampling theory". IEEE Trans. Signal Process. 63(24).
"""

from .greedy import entropy_greedy, mi_greedy
from .gsp_optimal import (
    gsp_e_optimal_select,
    gsp_qr_pivot_select,
    select_via_laplacian,
)
from .gumbel import (
    GumbelTrainConfig,
    gumbel_topk_select,
    gumbel_topk_select_multiseed,
)
from .reconstruction import blue_reconstruct, evaluate_selection_curve

__all__ = [
    "entropy_greedy",
    "mi_greedy",
    "gsp_qr_pivot_select",
    "gsp_e_optimal_select",
    "select_via_laplacian",
    "GumbelTrainConfig",
    "gumbel_topk_select",
    "gumbel_topk_select_multiseed",
    "blue_reconstruct",
    "evaluate_selection_curve",
]
