"""Small deterministic policy contract check, independent of encoder latency."""
import numpy as np
from multiagentfeed.models import AgentProfile, Post, PostType
from semantic import SemanticIndex


class Stub:
    def encode(self, texts):
        data = np.zeros((len(texts), 384), dtype=np.float32)
        data[:,0] = 1
        return data


def check():
    profiles = {a: AgentProfile(a, a if a != 'x' else '', '', {'t'} if a=='b' else set())
                for a in ('a','b','c','d','e','f','x')}
    index = SemanticIndex(profiles, Stub())
    addressed = Post('1','a',1,PostType.CONTRADICTION,'','report',{'t'},
                     {'x','f','e','unknown','a'},'d')
    for cap in (0,1,2):
        actual = index.rank(addressed,cap=cap)
        assert [h.agent_id for h in actual] == ['d','e','f','x'] + ['b','c'][:cap]
        assert [h.urgent for h in actual] == [True]*4 + [True,False][:cap]
    other = Post('2','a',2,PostType.STATUS,'','report',set(),set(),'a')
    assert index.rank(other,threshold=2.) == []
    assert [h.agent_id for h in index.rank(other,cap=10)] == list('bcdef')
    print('Five direct, cap and self checks passed')


if __name__ == '__main__':
    check()
