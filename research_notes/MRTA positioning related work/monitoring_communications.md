# Adaptive sampling and communication aware coordination

## Which environmental sensing papers motivate the application?

### Takeaway
Use adaptive/informative sampling as application context, not as a claim that the current simulator implements scientific information selection. Its clusters are synthetic; it does not estimate a physical field or select samples by information gain.

### Cited Findings
- **Amarjeet Singh, Andreas Krause, Carlos Guestrin, William J. Kaiser (2009), “Efficient Informative Sensing using Multiple Robots,” Journal of Artificial Intelligence Research 34, 707–755. DOI 10.1613/jair.2674.** Develops informative path planning under resource constraints: Gaussian-process modelling and mutual information, a single-robot approximation method (eSIP), and sequential allocation to multiple robots. Evaluates lake/river monitoring and sensor datasets. Useful foundational link between robot coordination, travel budgets, and environmental sensing. [Author preprint](https://arxiv.org/abs/1401.3462), [original journal PDF](https://lia.aaai.org/Papers/JAIR/Vol34/JAIR-3420.pdf), [author lab publication list](https://las.inf.ethz.ch/publications). **Date caution:** the paper is 2009; the arXiv deposit is 2014.
- **P. Stankiewicz, Y. T. Tan, M. Kobilarov (2021), “Adaptive sampling with an autonomous underwater vehicle in static marine environments,” Journal of Field Robotics 38, 572–597. DOI 10.1002/rob.22005.** Gaussian-process upper-confidence-bound sampling balances exploration and exploitation; branch-and-bound and cross-entropy planners account for vehicle motion constraints. Simulations and AUV field experiments, including dissolved-oxygen sensing, investigate concentrating measurements around regions of interest. This is a strong motivation for follow-up sampling after observations identify interesting regions. [Publisher abstract and citation](https://onlinelibrary.wiley.com/doi/full/10.1002/rob.22005).

### Inferences
- Singh is useful for explaining why sensing paths and resource allocation must be considered jointly. It is not a direct benchmark for completion-time minimization: it selects informative measurements under a budget, whereas the user's model must serve all revealed tasks.
- Stankiewicz is closer to the application story of observing and then increasing local sampling, but is a single-AUV adaptive sampling study, not a test of greedy multi-robot task reassignment or pseudo-depots.

### Gaps
- No verified paper in this focused search exactly matches sensor-triggered discrete clustered tasks plus pseudo-depot deployment. This does NOT establish novelty.
- Stankiewicz publisher page was searchable with abstract/citation but direct full-text retrieval returned 403. Claims above are abstract-level, not a full methodological appraisal.

## Which communication papers support the future extension?

### Takeaway
Positioning for task response and positioning for communication are distinct. A pseudo-depot becomes a rendezvous/relay mechanism only after defining communication ranges, meeting schedules, information propagation, and coordination guarantees.

### Cited Findings
- **Reza Khodayi-mehr, Yiannis Kantaros, Michael M. Zavlanos (2019), “Distributed State Estimation Using Intermittently Connected Robot Networks,” IEEE Transactions on Robotics 35(3), 709–724. DOI 10.1109/TRO.2019.2897865.** Uses small robot teams with scheduled intermittent communication and sampling-based motion planning that chooses measurements and meeting locations. Robots exchange measurements when physically close; team organization aims to reduce communication-only travel. This is especially relevant to the user's thought that pseudo-depots could become communication meeting points. [Author preprint](https://arxiv.org/abs/1805.01574), [full preprint](https://arxiv.org/html/1805.01574v2), [author university publication metadata](https://profiles.wustl.edu/en/publications/distributed-state-estimation-using-intermittently-connected-robot/). **Date caution:** preprint 2018, journal 2019.
- **Meng Guo, Michael M. Zavlanos (2018), “Multirobot Data Gathering Under Buffer Constraints and Intermittent Communication,” IEEE Transactions on Robotics 34(4), 1082–1097. DOI 10.1109/TRO.2018.2830370.** Source robots gather data; relay robots receive and upload it. Limited buffers and communication range require coordinated intermittent meetings. Tasks are expressed using local linear temporal logic specifications; the method couples motion and communication scheduling. Includes simulation and experimental evaluation. [Author preprint](https://arxiv.org/abs/1706.02092), [full preprint](https://arxiv.org/html/1706.02092v2), [author repository with published citation](https://github.com/MengGuo/interm_data_gather). **Date/title caution:** 2017 preprint says “Multi-Robot”; published 2018 citation says “Multirobot.”

### Inferences
- Khodayi-mehr et al. is the best future-work connection for choosing where/when robots meet while limiting travel. Its objective is state-estimation quality, not the user's service latency plus fleet movement.
- Guo and Zavlanos supplies a concrete data-collection/relay architecture if the future application requires data upload, but introduces heterogeneous roles, buffers, and temporal tasks absent from the current model.
- Neither paper means merely putting an idle robot at a pseudo-depot guarantees connectivity or prevents isolation; their communication coordination is explicit.

### Gaps
- Current scope has instantaneous centralized communication, so these papers belong in a clearly marked future-work paragraph, not as like-for-like experimental competitors.
- Do not claim these papers validate the user's specific deployment rule or that its energy trade-off will improve under communication constraints.
