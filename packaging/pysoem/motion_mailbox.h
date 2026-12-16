/* Private single-port mailbox transport for the cyclic Motion Server master.
 * No ecx_srconfirm, socket read, sleep, or retry on this path. */
#include "ethercat.h"
#include <string.h>

static ec_slavet *motion_slave(ecx_contextt *ctx, int slave)
{
    if (slave < 0 || slave >= *ctx->slavecount) return NULL;
    return &ctx->slavelist[slave + 1];
}

static int motion_sizes(ecx_contextt *ctx, int slave, int *out, int *in)
{
    ec_slavet *s = motion_slave(ctx, slave);
    if (!s) return -1;
    *out = s->mbx_l;
    *in = s->mbx_rl;
    return (*out >= 16 && *in >= 16 && *out <= EC_MAXMBX && *in <= EC_MAXMBX)
           ? 0 : -1;
}

static int motion_send(ecx_contextt *ctx, int slave, int phase,
                       const char *payload, int size)
{
    ecx_portt *port = ctx->port;
    ec_slavet *s = motion_slave(ctx, slave);
    ec_mbxbuft data = {0};
    int out, in;
    uint16 reg, len;
    uint8 cmd = EC_CMD_FPRD, idx;
    if (motion_sizes(ctx, slave, &out, &in) || size < 0 || size > out) return -1;
    switch (phase) {
    case 1: reg = ECT_REG_SM0STAT; len = 2; break;
    case 2:
        if (size < 9) return -1;
        reg = s->mbx_wo; len = (uint16)out; cmd = EC_CMD_FPWR;
        memcpy(data, payload, size);
        s->mbx_cnt = ec_nextmbxcnt(s->mbx_cnt);
        data[5] = (uint8)((s->mbx_cnt << 4) | ECT_MBXT_COE);
        break;
    case 3: reg = ECT_REG_SM1STAT; len = 2; break;
    case 4: reg = s->mbx_ro; len = (uint16)in; break;
    default: return -1;
    }
    idx = ecx_getindex(port);
    ecx_setupdatagram(port, &port->txbuf[idx], cmd, idx, s->configadr, reg, len, data);
    if (ecx_outframe(port, idx, 0) < 0) {
        ecx_setbufstat(port, idx, EC_BUF_EMPTY);
        return -1;
    }
    return idx;
}

/* ecx_inframe() caches replies for other live indices as EC_BUF_RCVD
 * while collecting the next process data. The Ethernet header is stripped. */
static int motion_poll(ecx_contextt *ctx, int idx, const char **data, int *wkc)
{
    ecx_portt *port = ctx->port;
    const uint8 *frame = port->rxbuf[idx];
    const ec_comt *received = (const ec_comt *)frame;
    const ec_comt *sent = (const ec_comt *)&port->txbuf[idx][ETH_HEADERSIZE];
    int len = etohs(sent->dlength) & 0x7ff;
    if (port->rxbufstat[idx] != EC_BUF_RCVD) return 0;
    if (len < 2 || len > EC_MAXMBX || received->index != idx ||
        received->command != sent->command || received->ADP != sent->ADP ||
        received->ADO != sent->ADO || received->dlength != sent->dlength ||
        received->elength != sent->elength) return -1;
    *data = (const char *)(frame + EC_HEADERSIZE);
    *wkc = frame[EC_HEADERSIZE + len] | (frame[EC_HEADERSIZE + len + 1] << 8);
    return len;
}

static void motion_release(ecx_contextt *ctx, int idx)
{
    ecx_setbufstat(ctx->port, idx, EC_BUF_EMPTY);
}
