import json, struct, tempfile, unittest
from pathlib import Path
from meshgate import audit, stage, AuditError

def glb(doc, binary=None):
    j=json.dumps(doc).encode(); j+=b' '*(-len(j)%4)
    chunks=struct.pack('<I4s',len(j),b'JSON')+j
    if binary is not None:
        binary+=b'\0'*(-len(binary)%4)
        chunks+=struct.pack('<I4s',len(binary),b'BIN\0')+binary
    return struct.pack('<4sII',b'glTF',2,12+len(chunks))+chunks

class MeshGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/'source.glb'; self.q=self.p.with_name('copy.glb')
    def write(self,**kwargs):
        self.p.write_bytes(glb({'asset':{'version':'2.0'},**kwargs}))
    def test_valid(self):
        self.write(meshes=[{}]); self.assertEqual(audit(self.p)['meshes'],1)
    def test_invalid_header(self):
        self.p.write_bytes(b'x'*25)
        with self.assertRaises(AuditError): audit(self.p)
    def test_truncated(self):
        self.write(); self.p.write_bytes(self.p.read_bytes()[:-1])
        with self.assertRaises(AuditError): audit(self.p)
    def test_buffer_bounds(self):
        self.p.write_bytes(glb({'asset':{'version':'2.0'},'buffers':[{'byteLength':4}],'bufferViews':[{'buffer':0,'byteLength':5}]},b'1234'))
        with self.assertRaises(AuditError): audit(self.p)
    def test_embedded_buffer(self):
        self.p.write_bytes(glb({'asset':{'version':'2.0'},'buffers':[{'byteLength':3}],'bufferViews':[{'buffer':0,'byteLength':3}]},b'123'))
        self.assertEqual(audit(self.p)['warnings'],[])
    def test_external_uri(self):
        self.write(buffers=[{'byteLength':1,'uri':'external.bin'}]); self.assertTrue(audit(self.p)['warnings'])
        with self.assertRaises(AuditError): stage(self.p,self.q,audit(self.p)['sha256'])
    def test_stage(self):
        self.write(); report=audit(self.p); stage(self.p,self.q,report['sha256']); self.assertEqual(self.p.read_bytes(),self.q.read_bytes())
    def test_hash_mismatch(self):
        self.write()
        with self.assertRaises(AuditError): stage(self.p,self.q,'0'*64)
        self.assertFalse(self.q.exists())
    def test_no_overwrite(self):
        self.write(); self.q.write_bytes(b'keep')
        with self.assertRaises(AuditError): stage(self.p,self.q,audit(self.p)['sha256'])
        self.assertEqual(self.q.read_bytes(),b'keep')
    def test_size_limit(self):
        self.write()
        with self.assertRaises(AuditError): audit(self.p,16)

if __name__=='__main__': unittest.main()
