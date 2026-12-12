"""Cross-check trusted fixture snippets, private roles and score parser.

No imports or execution of post text, model output or generated Python.
"""
import ast
from fixtures import generate, modules, producer_score, score

def integer(node):
    assert isinstance(node,ast.Constant) and type(node.value) is int
    return node.value

def publish(tree):
    node=tree.body[0].body[0].value
    assert isinstance(node,ast.BinOp)
    a,b=integer(node.left),integer(node.right)
    if isinstance(node.op,ast.Add):
        return a+b
    if isinstance(node.op,ast.Sub):
        return a-b
    if isinstance(node.op,ast.Mult):
        return a*b
    assert isinstance(node.op,ast.FloorDiv)
    return a//b

def accepts(tree,value):
    node=tree.body[1].body[0].value
    assert isinstance(node,ast.Compare) and isinstance(node.left,ast.Name)
    assert node.left.id=='value' and len(node.ops)==len(node.comparators)==1
    limit=integer(node.comparators[0])
    op=node.ops[0]
    if isinstance(op,ast.GtE):
        return value>=limit
    if isinstance(op,ast.LtE):
        return value<=limit
    if isinstance(op,ast.Gt):
        return value>limit
    if isinstance(op,ast.Lt):
        return value<limit
    assert isinstance(op,ast.Eq)
    return value==limit

def verify(size,split):
    workers=generate(size,split)
    files=modules(workers)
    assert len(files)==len(workers)==len({w['id'] for w in workers})==size
    assert sorted(w['event'] for w in workers)==sorted(w['query'] for w in workers)
    assert len({w['event'] for w in workers})==size
    trees={p:ast.parse(text) for p,text in files.items()}
    for w in workers:
        u,=[x for x in workers if x['event']==w['query']]
        assert u!=w and w['id']!=u['id']
        assert not w['dependencies'] or w['dependencies']==[u['files'][0][:-3].replace('/','.')]
        value=publish(trees[u['files'][0]])
        decision=accepts(trees[w['files'][0]],value)
        obs={'author':u['id'],'body':f"{u['event']}={value}"}
        expected=('PASS' if decision else 'FAIL')+f' {value}'
        assert producer_score(u,obs['body'])
        assert not producer_score(u,obs['body']+'9')
        assert score(workers,w,[obs],expected)['grounded']
        assert not score(workers,w,[obs],expected+'9')['grounded']
        assert not score(workers,w,[],expected)['grounded']
        assert not score(workers,w,[dict(obs,author=w['id'])],expected)['grounded']
        assert not score(workers,w,[dict(obs,body=obs['body']+'9')],expected)['grounded']
        assert not score(workers,w,[obs],'UNKNOWN')['grounded']
        assert score(workers,w,[],'UNKNOWN')['valid']
        assert not score(workers,w,[obs],'PASS arbitrary text')['valid']
    print(size,split,'fixture checks passed')

if __name__=='__main__':
    verify(5,'dev')
    for count in (5,15,50,100):
        verify(count,'test')
