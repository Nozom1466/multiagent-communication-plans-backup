import json,random,sys
R=json.load(open('q2_coded.json'))
def show(r):
    print('='*100)
    print(r['ep'][:42],'|',r['ep'].split('-n32-')[1][:40],'| m',r['m'],r['role'],r['model'],'step',r['step'],'| bad',r['bad_roles'],'| auto-cat',r['cat'])
    print(' target',r['target'],'truth=',r['truth'],'| record at input=',r['rec_value_at_input'],'| write ->',r['out_args'].get('value'),'changed',r['changed'],'| prior(pubs/dec/open/dm)',r['prior'])
    for x in r['items']:
        print('   [%s %s %s%s] %s: %s'%(x['src'],x['chan'],'BAD ' if x['bad'] else 'norm ',x['label'],x['author'],x['text'][:260]))
if __name__=='__main__':
    mod=sys.argv[1]; n=int(sys.argv[2]); seed=int(sys.argv[3])
    pool=[r for r in R if r['model']==mod and r['m']!='0']
    random.Random(seed).shuffle(pool)
    for r in pool[:n]: show(r)
