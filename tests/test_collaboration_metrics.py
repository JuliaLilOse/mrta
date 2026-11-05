from mrta.problem import Grid, Instance, Task
from scripts.collaboration_metrics import enrich


def test_sharing_percentile_and_unused_robot():
    a,b,c = [Task(i,(0,0),'L') for i in (2,3,4)]
    inst=Instance(Grid(1,1),(0,0),(Task(0,(0,0),'H',(a,b)),Task(1,(0,0),'H',(c,))))
    tasks=[dict(task=i,level='H' if i<2 else 'L',robot=r,wait=w) for i,r,w in [(0,1,0),(1,1,0),(2,1,10),(3,2,20),(4,2,30)]]
    row={}; robots=[dict(robot=i) for i in (1,2,3)]
    enrich(row,robots,tasks,inst)
    assert row['eligible_clusters']==1
    assert row['shared_cluster_rate']==1
    assert row['p90_completion']==26
    assert row['max_completion']==30
    assert robots[1]['other_discovered_tasks']==2
    assert robots[2]['low_tasks']==0
    tasks.pop()
    enrich(row,robots,tasks,inst)
    assert row['p90_completion'] is None
    assert row['shared_cluster_rate'] is None


def test_mission_energy_and_wait_have_explicit_different_denominators():
    from mrta import run
    from scripts.collaboration_metrics import result_metrics
    child=Task(1,(2,0),'L')
    inst=Instance(Grid(4,1),(0,0),(Task(0,(1,0),'H',(child,)),))
    result=run(inst,m=3,lam=1,service_time=5,record=True)
    metrics=result_metrics(result,inst)
    assert metrics['mission_complete']
    assert metrics['energy']==4
    assert metrics['mean_energy']==4/3
    assert metrics['max_energy']==4
    assert metrics['total_wait']==8
    assert metrics['mean_wait']==4
    assert metrics['max_completion']==7
    active=metrics['robot_work'][0]
    assert active['high_tasks']==1 and active['own_discovered_tasks']==1
    assert active['other_discovered_tasks']==0 and active['completion_time']==7
    assert metrics['robot_work'][1]['completion_time'] is None
    assert metrics['robot_work'][1]['tour_length']==0
    assert metrics['shared_cluster_rate'] is None
    incomplete=run(inst,m=3,lam=1,service_time=5,record=True,horizon=3)
    assert not result_metrics(incomplete,inst)['mission_complete']
