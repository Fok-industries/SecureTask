"""Install cryptography>=44. The benchmark measures hashing only, outside the JVM."""
import hashlib, statistics, time, math
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
salt=b'0123456789abcdef'
pw=b'benchmark-demo'
def argon():
    return Argon2id(salt=salt,length=32,iterations=5,lanes=1,memory_cost=7168).derive(pw)
def pbkdf():
    return hashlib.pbkdf2_hmac('sha512',pw,salt,210000,32)
for fn in argon,pbkdf:
    fn()
    samples=[]
    for _ in range(21):
        t=time.process_time()
        fn()
        samples.append(time.process_time()-t)
    h=statistics.median(samples)
    print(fn.__name__, 'median CPU ms', round(h*1000,3))
    for n in (1000,10000,100000):
        rate=n*.3/600
        cpu=rate*(h+.020)
        print(n,rate,round(cpu,4),max(2,math.ceil(cpu/.7)))
