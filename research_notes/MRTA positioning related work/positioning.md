# Idle positioning and anticipatory routing

## Which papers directly support pseudo depots and selective deployment?

### Takeaway
The closest conceptual literature uses the terms waiting strategies, idle vehicle repositioning, and anticipatory routing rather than pseudo-depots. The useful distinction is whether positioning improves future service enough to justify the repositioning travel; these papers support that framing without proving the user's method is novel.

### Cited Findings
- **Jürgen Branke, Martin Middendorf, Guntram Noeth, and Maged Dessouky (2005), “Waiting Strategies for Dynamic Vehicle Routing,” Transportation Science 39(3), 298–312. DOI 10.1287/trsc.1040.0095.** Studies where vehicles should wait along otherwise fixed tours to accommodate one additional customer at an initially unknown location. Waiting strategies improve feasible insertion probability and reduce average detour. Publisher abstract verified; institutional bibliographic record corroborated. [Publisher](https://pubsonline.informs.org/doi/10.1287/trsc.1040.0095), [KIT record](https://publikationen.bibliothek.kit.edu/1000016123).
- **Martin Pouls, Nitin Ahuja, Katharina Glock, and Anne Meyer, “Adaptive forecast-driven repositioning for dynamic ride-sharing,” Annals of Operations Research 350, 235–268 (2025; first online 16 February 2022). DOI 10.1007/s10479-022-04560-3.** Centralized repositioning uses demand forecasts and current fleet configuration. A mixed-integer model seeks better anticipated request acceptance while reducing repositioning travel; parameters adapt with demand and supply. Publisher full text is open access. This is the stronger journal follow-up to the 2020 paper below, so choose it rather than counting both as independent approaches. [Open-access article](https://link.springer.com/article/10.1007/s10479-022-04560-3).
- **Martin Pouls, Anne Meyer, and Nitin Ahuja (2020), “Idle Vehicle Repositioning for Dynamic Ride-Sharing,” Computational Logistics, ICCL 2020, LNCS 12433, 507–521. DOI 10.1007/978-3-030-59747-4_33.** Forecast-driven centralized model balances anticipated demand coverage and repositioning travel. Dispatching uses an insertion heuristic while repositioning is a separate module. This makes a useful architectural comparison with the user's interchangeable planner and idle policy. [Author manuscript](https://arxiv.org/abs/2008.07957), [Full text](https://arxiv.org/html/2008.07957v1), [Institutional proceedings metadata](https://publikationen.bibliothek.kit.edu/1000164516).
- **Hamid R. Sayarshad and Joseph Y. J. Chow (2017), “Non-myopic relocation of idle mobility-on-demand vehicles as a dynamic location-allocation-queueing problem,” Transportation Research Part E 106, 60–77. DOI 10.1016/j.tre.2017.08.003.** Proposes queueing-based idle relocation that anticipates future demand and vehicle availability rather than considering immediate allocation only. The author manuscript explicitly frames prepositioning together with relocation costs. [Author manuscript hosted by US DOT](https://rosap.ntl.bts.gov/view/dot/42407/dot_42407_DS1.pdf), [Repository record](https://rosap.ntl.bts.gov/view/dot/42407).

### Inferences
- Branke is probably the first read for the user: directly motivates retaining a useful field position to reduce future detours. Difference: its time-constrained insertion of one customer into fixed tours is not clustered task discovery caused by sensor visits.
- The Pouls journal article is the closest design inspiration for selective deployment: model both current fleet availability and relocation cost. Difference: passenger pickup/dropoff, forecast demand and rejection constraints, rather than a finite sampling mission that reveals work endogenously. Do not transfer its performance numbers to the user's setting.
- Sayarshad–Chow is optional deeper reading for anticipating busy/available robots and service workload. Its queueing framework may be more elaborate than needed for a one-month extension.
- None establishes that pseudo-depots reduce energy in the user's problem. Distance or travel time in these papers is not automatically a physical energy model.

### Gaps
- Novelty of the user's particular sensor-triggered cluster discovery plus selective waiting policy has not been established by this targeted shortlist.
- Branke was verified through its publisher abstract, not its entire algorithmic derivation; do not make detailed algorithm claims beyond that.

## Which paper helps justify waiting metrics and service times?

### Takeaway
One especially useful robotics paper explicitly separates request waiting from total system time and evaluates both mean and tail waiting. It is stronger support for metric definitions than simply adding more plots.

### Cited Findings
- **Alexander Botros, Barry Gilhuly, Nils Wilde, Armin Sadeghi, Javier Alonso-Mora, and Stephen L. Smith (2023), “Optimizing Task Waiting Times in Dynamic Vehicle Routing,” IEEE Robotics and Automation Letters 8(9), 5520–5527. DOI 10.1109/LRA.2023.3295251.** Introduces a batch policy using powers of accumulated waiting times and evaluates mean and 95th-percentile waiting under moderate loads. Its model includes on-site service durations. It defines waiting from request arrival until service starts, and system time until service completes. Tasks arrive stochastically, and robots need not return to a depot. [Author manuscript](https://arxiv.org/abs/2307.03984), [Full text, Section II](https://arxiv.org/html/2307.03984v1), [Publisher](https://ieeexplore.ieee.org/abstract/document/10182299).

### Inferences
- Read this alongside Branke/Pouls: it helps clarify that the user's mission-start completion time differs from response after task discovery. It does not invalidate the user's chosen objective, but the definitions must be explicit.
- The stochastic stream and long-run stability setting differ from a finite mission whose discoveries depend on robot routes. Do not imply its theoretical guarantees apply to the user's heuristic.

### Gaps
- This paper does not evaluate pseudo-depots or the user's weighted sum of completion time and fleet movement.
