/* Standalone PCP-OS test of RoBird training and reuse, with the three fixed
   images generated alongside this file. This sparse host is only for the
   bounded 256-byte fixture and its trusted manifest. */
typedef unsigned int U;
typedef unsigned long long W;
typedef unsigned char B;
extern void emp_sysv(void *);
__asm__(".global _start\n_start:\n cld\n andq $-16,%rsp\n call trial\n ud2\n");
static void done(W c) {
  __asm__ volatile("syscall" ::"a"(60L), "D"(c) : "rcx", "r11", "memory");
  __builtin_unreachable();
}
static void send(B *b, W n) {
  while (n) {
    long ret;
    __asm__ volatile("syscall"
                     : "=a"(ret)
                     : "a"(1L), "D"(1L), "S"(b), "d"(n)
                     : "rcx", "r11", "memory");
    if (ret < 1)
      done(1);
    n -= ret;
    b += ret;
  }
}
static B mb[16384] __attribute__((aligned(64))), *in = mb + 512, *out = mb + 32;
static B enc[8192 + 8], decoded[257], stream[8192 * 2 + 48], carry[56], req[64];
static U reg[8], calls, used;
#define M (1u << 18)
static U keys[M];
static unsigned short prior[23050];
static unsigned short words[M];
static U readN(const B *p, U n) {
  U val = 0;
  for (U j = 0; j < n; j++)
    val |= (U)p[j] << (8 * j);
  return val;
}
static void writeN(B *p, U val, U n) {
  for (U i = 0; i < n; i++)
    p[i] = (B)(val >> (8 * i));
}
static void cp(B *dest, const B *src, U n) {
  for (U i = 0; i < n; i++)
    dest[i] = src[i];
}
#include "gallery.h"
static U find(U a) {
  if (a >= NWORDS + 257)
    done(1);
  U h = (a * 2654435769u) >> 14;
  while (keys[h] && keys[h] != a + 1)
    h = (h + 1) & (M - 1);
  return h;
}
static U get(U a) { return words[find(a)]; }
static void put(U a, U w) {
  U k = find(a);
  if (!keys[k] && ++used > M / 2)
    done(1);
  keys[k] = a + 1;
  words[k] = w;
}
static U field(const int *f) {
  return (readN(req + f[0], f[1]) >> f[2]) * f[3];
}
static U run(U mode, const B *data, U len, B *dst, U max) {
  U addr[32], idx = 0, at = 0, np = 0, n = 0;
  for (U i = 0; i < M; i++) {
    words[i] = 0;
    keys[i] = 0;
  }
  used = 0;
  // Each job gets fresh context, alphabet, match index and position.
  if (mode != 2)
    for (U i = 0; i < 23050; i++)
      if (prior[i])
        put(LEARNED + i, prior[i]);
  for (U i = 0; i < 64; i++)
    req[i] = 0;
  for (U i = 0; i < 56; i++)
    carry[i] = 0;
  for (U i = 0; i < 8; i++)
    reg[i] = 0;
  carry[0] = mode;
  writeN(carry + 32, 256, 4);
  while (idx != 255) {
    if (idx > 2 || ++n > 3074)
      done(1);
    const int *m = imgs[idx];
    for (U i = 0; i < 256; i++)
      in[i] = 0;
    writeN(mb + 496, sizes[idx], 4);
    writeN(mb + 500, m[0], 4);
    writeN(mb + 504, 1048576, 4);
    cp(mb + 1024, code[idx], sizes[idx]);
    for (U j = 0; j < 4; j++)
      if (at + j < len)
        in[1 + j] = data[at + j];
    cp(in + 5, carry, 56);
    for (U j = 0; j < ec[idx]; j++) {
      const int *e = echoes[idx][j];
      cp(in + e[0], req + e[1], e[2]);
    }
    for (U j = 0; j < gc[idx]; j++) {
      const int *g = gathers[idx][j];
      U a = g[2] + field(g + 4) + (g[3] < 0 ? 0 : reg[g[3]]);
      if (g[8]) {
        U va = g[9] + field(g + 11) + (g[10] < 0 ? 0 : reg[g[10]]);
        U v = get(va);
        if (g[15] == 2)
          v |= get(va + 1) << 16;
        a += (v & (U)g[16]) * g[17];
      }
      addr[j] = a;
      for (U k = 0; k < g[1]; k++)
        writeN(in + g[0] + 2 * k, get(a + k), 2);
    }
    emp_sysv(mb);
    if (readN(mb, 4) != 0 || readN(mb + 12, 4) != (U)m[1] || out[2] > 4 ||
        np + out[2] > max || at + out[1] > len)
      done(1);
    calls++;
    at += out[1];
    for (U j = 0; j < out[2]; j++)
      dst[np++] = out[7 - j];
    for (U j = 0; j < wc[idx]; j++) {
      const int *e = writes[idx][j];
      U gi = e[0];
      for (U k = 0; k < gathers[idx][gi][1]; k++)
        put(addr[gi] + k, readN(out + e[1] + 2 * k, 2));
    }
    if (m[2] >= 0) {
      U p = m[2];
      if (p + 1 + 6 * out[p] > (U)m[1])
        done(1);
      for (U j = 0; j < out[p]; j++) {
        U q = p + 1 + j * 6;
        put(readN(out + q, 4), readN(out + q + 4, 2));
      }
    }
    if (m[3] >= 0) {
      U p = m[3];
      if (p + 1 + 4 * out[p] > (U)m[1])
        done(1);
      for (U j = 0; j < out[p]; j++) {
        U a = readN(out + p + 1 + j * 4, 4);
        for (U k = 0; k < 15; k++)
          put(a + k, 0);
      }
    }
    if (m[4] >= 0)
      for (U j = 0; j < 8; j++)
        reg[j] = readN(out + m[4] + 4 * j, 4);
    cp(req, out + m[5], m[6]);
    cp(carry, out + m[7], 56);
    idx = out[0];
  }
  if (at != len || n != 3074)
    done(1);
  if (mode == 1 && readN(carry + 40, 4) != readN(carry + 48, 4))
    done(1);
  return np;
}
void trial(void) {
  if (run(2, donor, 256, enc, 0) != 0)
    done(1);
  U nonzero = 0;
  for (U i = 0; i < 23050; i++) {
    prior[i] = get(LEARNED + i);
    if (prior[i] != expected_prior[i])
      done(2);
    nonzero += prior[i] != 0;
  }
  if (!nonzero)
    done(3);
  U sz = run(0, original, 256, enc, sizeof(enc));
  if (run(1, enc, sz, decoded, 256) != 256 || calls != 9222)
    done(4);
  for (U i = 0; i < 256; i++)
    if (decoded[i] != original[i])
      done(5);
  // Emit the raw payload. The parent compares this with the independent twin.
  const char *hex = "0123456789abcdef";
  cp(stream, (const B *)"ROBIRD ", 7);
  for (U j = 0; j < sz; j++) {
    stream[7 + 2 * j] = hex[enc[j] >> 4];
    stream[8 + 2 * j] = hex[enc[j] & 15];
  }
  stream[7 + sz * 2] = 10;
  send(stream, 8 + sz * 2);
  done(0);
}
