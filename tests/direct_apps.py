"""Full-output and diagnostic tests for the two directly transmitted applications."""
from direct import ROOT, Engine, MAX, NONE, Result, blocks, json, product, random, sha256, struct

FILES = {"admit":"43076401e50428eced6c08bb0b3f52b204983c47467e2559c30689a7a35e90a8",
         "charge":"fb860f7d4c6d5f1383eb5159502bca634809ba2b0b1fad5f5129e90c67104628"}


def image(name):
    binary = (ROOT/"examples/direct"/(name+".acr")).read_bytes()
    if sha256(binary).hexdigest()!=FILES[name]:
        raise ValueError("application image",name)
    return binary


def admit(mask,q):
    if q > 64:
        return Result(37,56,6,bound=465)
    indices = [i for i in range(64) if mask>>i & 1]
    ok = q <= len(indices)
    cost = 17 + 3*q + 4*min(len(indices),q)
    taken = sum(1<<i for i in indices[:q]) if ok else 0
    return Result(0,NONE,cost,int(ok),struct.pack("<QQ",mask-taken,taken),465)


def charge(r,inc,cap,q):
    if r > cap:
        return Result(37,104,12,bound=25)
    limit = min(r+inc,cap)
    take = q if limit >= q else 0
    return Result(0,NONE,25,int(limit>=q),struct.pack("<QQ",limit-take,take),25)


def corpus(name):
    rng = random.Random(8311)
    edges = [0,1,2,3,255,256,(1<<32)-1,1<<32,(1<<63)-1,1<<63,MAX-1,MAX]
    if name=="admit":
        for a,b in product([*range(256),*edges[4:],0x800000000000002a],range(256)):
            yield struct.pack("<QB",a,b),admit(a,b)
        for _ in range(12000):
            m,q = rng.getrandbits(64),rng.randrange(65)
            yield struct.pack("<QB",m,q),admit(m,q)
    elif name=="charge":
        for values in product(edges,repeat=4):
            yield struct.pack("<4Q",*values),charge(*values)
        for _ in range(24000):
            values = [rng.getrandbits(64) for _ in range(4)]
            yield struct.pack("<4Q",*values),charge(*values)
    else:
        raise ValueError("application")


def campaign(name,engines):
    buf = image(name)
    stats = {}
    transcript = sha256(buf)
    def check(data,budget,want):
        expected = want.encode()
        if blocks.run(buf,data,budget) != want:
            raise ValueError(name,data.hex(),budget,"model",blocks.run(buf,data,budget),want)
        for machine in engines:
            if machine.run(buf,data,budget,fill=budget%256)!=expected:
                raise ValueError(name,data.hex(),budget,"engine")
        stats[want.status] = stats.get(want.status,0)+1
        transcript.update(struct.pack("<II",len(data),budget)+data+expected)

    for i,(data,want) in enumerate(corpus(name)):
        check(data,want.spent,want)
        if i%71 == 0 or want.spent == 465:
            check(data,0,Result(32,16,bound=want.bound))
            last = want.offset if want.status else len(buf)-8
            check(data,want.spent-1,Result(32,last,want.spent-1,bound=want.bound))
            check(data[:-1],0,Result(12,10))
    return dict(statuses=stats, count=sum(stats.values()),sha256=transcript.hexdigest())


if __name__ == "__main__":
    engines = [Engine(True),Engine(compact=True)]
    print(json.dumps({k:campaign(k,engines) for k in FILES}))
