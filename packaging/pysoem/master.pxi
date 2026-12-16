cdef extern from "motion_mailbox.h":
    int motion_sizes(cpysoem.ecx_contextt *, int, int *, int *)
    int motion_send(cpysoem.ecx_contextt *, int, int, const char *, int)
    int motion_poll(cpysoem.ecx_contextt *, int, const char **, int *)
    void motion_release(cpysoem.ecx_contextt *, int)

# CdefMaster methods
cdef int _motion_slot  # zero means idle, otherwise SOEM index + 1

def _mbx_sizes(self, int slave):
    cdef int outgoing, incoming
    self.check_context_is_initialized()
    if motion_sizes(&self._ecx_contextt, slave, &outgoing, &incoming):
        raise ValueError("Invalid slave or CoE mailbox dimensions")
    return outgoing, incoming

def _mbx_send(self, int slave, int phase, bytes payload):
    cdef int idx
    self.check_context_is_initialized()
    if self._motion_slot:
        raise RuntimeError("Outstanding mailbox frame")
    idx = motion_send(&self._ecx_contextt, slave, phase, payload, len(payload))
    if idx < 0:
        raise OSError("Mailbox frame transmission failed")
    self._motion_slot = idx + 1

def _mbx_poll(self):
    cdef const char *data = NULL
    cdef int length, wkc = 0
    self.check_context_is_initialized()
    if not self._motion_slot:
        raise RuntimeError("No outstanding mailbox frame")
    length = motion_poll(&self._ecx_contextt, self._motion_slot - 1, &data, &wkc)
    if length == 0:
        return None
    try:
        if length < 0:
            raise OSError("Unexpected EtherCAT mailbox reply")
        return wkc, data[:length]
    finally:
        self._mbx_discard()

def _mbx_discard(self):
    if self._motion_slot:
        motion_release(&self._ecx_contextt, self._motion_slot - 1)
        self._motion_slot = 0
