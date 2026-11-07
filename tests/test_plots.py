"""Numerical plot summaries and faithful display of means and ranges."""
import pandas as pd
import matplotlib.pyplot as plt
from scripts.figures.plot import draw_tradeoff


def test_service_axes_fit_their_own_ranges_without_clipping_whiskers(tmp_path,monkeypatch):
    stats=pd.DataFrame([
        dict(service_time=service,algorithm='greedy',idle='home',lam=lam,
             travel=travel,completion=50,travel_sd=10,completion_sd=5)
        for service,choices in [(0,[100,150]),(20,[1000,1200])]
        for lam,travel in zip([0,.5],choices)])
    settings=dict(services=[0,20],lambdas=[0,.5],robots=2,seeds=[0,1])
    series=[('greedy','home','Greedy + home','#333333','-','o')]
    figures=[]
    close=plt.close
    monkeypatch.setattr(plt,'close',lambda fig:figures.append(fig))
    draw_tradeoff(stats,series,settings,tmp_path)
    fig=figures[-1]
    try:
        for ax,service in zip(fig.axes,settings['services']):
            panel=stats[stats.service_time.eq(service)]
            low,high=ax.get_xlim()
            assert low < (panel.travel-panel.travel_sd).min()
            assert high > (panel.travel+panel.travel_sd).max()
            assert high-low < 1.2*((panel.travel+panel.travel_sd).max()-(panel.travel-panel.travel_sd).min())
        assert not fig.axes[0].get_shared_x_axes().joined(*fig.axes)
    finally:
        close(fig)


def test_boxplots_show_mean_for_skewed_values_and_hide_median(tmp_path,monkeypatch):
    from matplotlib.axes import Axes
    from scripts.figures.plot import draw_boxes
    captured=[]
    original=Axes.boxplot
    def capture(self,*args,**kwargs):
        artists=original(self,*args,**kwargs)
        captured.append(artists)
        return artists
    monkeypatch.setattr(Axes,'boxplot',capture)
    data=pd.DataFrame([dict(seed=0,service_time=0,algorithm='greedy',idle='home',lam=.5,value=value)
                       for value in [0,0,0,0,100]])
    settings=dict(services=[0],lambdas=[.5],robots=1,seeds=[0])
    series=[('greedy','home','Greedy + home','#333333','-','o')]
    stats=draw_boxes(data,'value','example','Example','Value','',settings,series,tmp_path)
    assert stats[0]['mean']==20 and stats[0]['median']==0
    assert captured[0]['means'][0].get_ydata()[0]==20
    assert not captured[0]['medians'][0].get_visible()
    assert captured[0]['fliers']==[]
    low,high=captured[0]['means'][0].axes.get_ylim()
    assert low<=0 and 20<high<100  # Focus on the box/mean without discarding the extreme from statistics.

    for line in captured[0]['whiskers']+captured[0]['caps']+captured[0]['means']:
        assert all(low<=v<=high for v in line.get_ydata())
    # A second distribution has whiskers beyond its box and mean: keep them fully visible.
    data['value']=[0,1,2,3,4]
    draw_boxes(data,'value','whiskers','Example','Value','',settings,series,tmp_path)
    low,high=captured[-1]['means'][0].axes.get_ylim()
    assert low<=0 and 4<high<=5
    for line in captured[-1]['whiskers']+captured[-1]['caps']:
        assert all(low<=v<=high for v in line.get_ydata())


def test_single_setting_mean_can_lie_outside_middle_fifty_percent(tmp_path,monkeypatch):
    import pandas as pd
    from matplotlib.axes import Axes
    from scripts.figures.plot import draw_collaboration
    points=[]
    original=Axes.plot
    def capture(self,x,y,*args,**kwargs):
        points.extend(y)
        return original(self,x,y,*args,**kwargs)
    monkeypatch.setattr(Axes,'plot',capture)
    summary=pd.DataFrame([dict(algorithm='greedy',idle='home',service_time=0,lam=.5,
                               metric='collaboration',mean=20,median=0,q1=0,q3=0)])
    settings=dict(services=[0],lambdas=[.5],robots=2,seeds=list(range(5)))
    draw_collaboration(summary,'collaboration','Pickups','', 'Pickup rate (%)',settings,
                       [('greedy','home','Greedy + home')],tmp_path)
    assert points==[20]
