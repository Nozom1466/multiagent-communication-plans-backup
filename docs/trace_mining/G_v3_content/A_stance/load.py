import csv
csv.field_size_limit(10**9)
T='/data/user_data/demiw/capstone_md/nb32_content/out/tables/'
def load_pubs():
    return [x for x in csv.DictReader(open(T+'pubs.csv')) if x['main']=='1']
def load_eps():
    return {x['ep']:x for x in csv.DictReader(open(T+'episodes.csv'))}
