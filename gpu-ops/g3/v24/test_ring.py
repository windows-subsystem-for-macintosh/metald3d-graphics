# SPDX-License-Identifier: GPL-3.0-or-later
"""Host-only tests for IDMF/IDAK and generation checks; no GPU required."""
from panel_accel import Engine,Metrics
import unittest,os,struct,socket,fcntl,array
from pathlib import Path
from unittest.mock import Mock
class TestRing(unittest.TestCase):
    def setUp(self):
        self.tx,self.rx=socket.socketpair()
        self.tx.settimeout(1);self.rx.settimeout(1)
        self.e=object.__new__(Engine)
        self.e.ring=True;self.e.fd=None;self.e.last_serial=0
        self.e.shared=self.e.acked=0
        self.e.ptr=1;self.e.dll=Mock();self.e.stats=Metrics()
        self.e.mode='adreno'
        self.e.stats.tick_freq=19200000
        self.e.stats.submits=1
        self.e.history=Path('/dev/null/unused')
        self.e.last=0
        self.e.dll.wsm_receive.return_value=0
    def tearDown(self):
        self.tx.close();self.rx.close()
        if self.e.fd is not None:os.close(self.e.fd)
    def header(self,seal=0x17,n=3,length=8192000):
        fd=os.memfd_create('wsm-test',3)
        try:
            os.ftruncate(fd,n*length)
            fcntl.fcntl(fd,fcntl.F_ADD_SEALS,seal)
            self.tx.sendmsg([struct.pack('<4sIII',b'IDMF',n,length,2)],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))])
            self.tx.sendall(struct.pack('<4sIII',b'IDMB',1280,800,4))
            return self.e.header(self.rx,lambda s,n:s.recv(n))
        finally:os.close(fd)
    def test_ok(self):
        self.assertEqual(self.header(),(0x424d4449,1280,800,4))
        self.assertFalse(os.get_inheritable(self.e.fd))
        with self.assertRaises(OSError):os.ftruncate(self.e.fd,0)
        self.assertIsNone(self.e.receive(self.rx,0,False,4,True))
        self.assertEqual(self.tx.recv(20),struct.pack('<4sIIII',b'IDAK',0,4,0,0))
        self.assertEqual(self.e.shared,self.e.acked)
    def test_stale(self):
        self.header()
        self.e.receive(self.rx,1,False,9,True)
        for n in (4,9,10,15):
            with self.assertRaises(RuntimeError):self.e.receive(self.rx,1,False,n,True)
        self.assertEqual(self.e.acked,1)
    def test_no_ack_on_failed_submit(self):
        self.header();self.e.dll.wsm_receive.return_value=-3
        with self.assertRaises(RuntimeError):self.e.receive(self.rx,0,False,4,True)
        self.assertEqual(self.e.acked,0)
    def test_no_fake_gpu(self):
        self.header();self.e.stats.submits=0
        with self.assertRaises(RuntimeError):self.e.receive(self.rx,0,False,4,True)
        self.assertEqual(self.e.acked,0)
    def test_wrong_transport(self):
        with self.assertRaises(RuntimeError):self.e.receive(self.rx,0,False,4,False)
    def test_bad_size(self):
        with self.assertRaises(RuntimeError):self.header(length=4096)
        self.assertIsNone(self.e.fd)
    def test_unsealed(self):
        with self.assertRaises(RuntimeError):self.header(seal=0)
        self.assertIsNone(self.e.fd)
if __name__=='__main__':unittest.main()
