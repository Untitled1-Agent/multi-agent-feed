"""Start one private CPU-only OpenJev instance and close it after the board drains."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from http.client import HTTPConnection

def main(model,work,docs):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    model=Path(model).resolve(strict=True)
    env=dict(os.environ,OPENJEV_PORT=str(port),OPENJEV_HOST='127.0.0.1',OPENJEV_BACKEND='verdict',
             OPENJEV_DEVICE='cpu', OPENJEV_VERDICT_MODEL=str(model), HF_HUB_OFFLINE='1',
             OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false')
    start=time.monotonic()
    service=subprocess.Popen([sys.executable,'-m','openjev'],env=env)
    try:
        while time.monotonic()-start<40:
            if service.poll() is not None:
                raise RuntimeError('OpenJev startup failed')
            conn=HTTPConnection('127.0.0.1',port,timeout=.5)
            try:
                conn.request('GET','/health')
                if conn.getresponse().status==200:
                    break
            except OSError:
                pass
            finally:
                conn.close()
            time.sleep(.25)
        else:
            raise TimeoutError('OpenJev did not start')
        print('Startup seconds',round(time.monotonic()-start,3),flush=True)
        subprocess.run([sys.executable,'-B',str(Path(__file__).with_name('rerank.py')),
                        'board',work,docs,'--port',str(port)],check=True,timeout=60)
    finally:
        service.terminate()
        try:
            service.wait(timeout=6)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()
    print('Elapsed seconds',round(time.monotonic()-start,3))

if __name__=='__main__':
    main(*sys.argv[1:])
