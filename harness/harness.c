/* Knights of the Round (CPS1) host harness for the translated 68000 C (work/prog_exec.c).
 * Non-commercial research; see LICENSE. Loads's assembled work/prg.bin, stubs CPS1 I/O,
 * drives IRQ2 (VBlank) once per "frame". Since M8A the translator formally
 * enables IDLE_PC=0xDC8, so cpu_run() itself returns at the scheduler idle
 * point with C.pc=0xDC8; the harness no longer longjmps out of the TRACE hook
 * there (that was the pre-M8A workaround while IDLE_PC was disabled).
 *
 * Idle point: 0xDC8 = scheduler scan finished (16 tasks, none with state>=4),
 * about to bra back to 0xD9E and spin waiting for the VBlank flag at $FF814C
 * (set by the IRQ2 handler at 0xC24). See INTERFACE.md for the full analysis.
 * Returning at 0xDA8 (scan top) would fire 16+ times per scan; 0xDC8 fires once
 * per completed scan with no ready task. Resume: next cpu_run() entry takes
 * IRQ2, the handler rtes to 0xDC8, dispatch enters via the translator's R_
 * label (not L_), executes bra $d9e and rescans -- idle cannot re-trigger
 * without a scan in between.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include <time.h>
#include "rt.h"

Cpu C;
/* ncd is defined by split run.c; single-file prog_exec.c never references it */
u32 nret;
unsigned long rcalls[1024];

/* ---- memory backing ---- */
static u8 rom[0x100000];          /* 0x000000-0x0FFFFF program ROM */
static u8 page80[0x10000];        /* 0x800000 CPS-A/B regs + inputs shadow, init 0xFF */
static u8 gfx[0x30000];           /* 0x900000-0x92FFFF scroll/sprite/palette RAM */
static u8 wram[0x10000];          /* 0xFF0000-0xFFFFFF work RAM (also WRP target) */

static unsigned long long n_read[256], n_write[256];   /* per 64K page */
static unsigned long long io_writes_181, io_writes_189; /* sound latch (stub: record only) */
static u8 snd_last_181, snd_last_189;
static u16 cpsb_144, cpsb_146, cpsb_15e;                /* CPS-B multiply operands (stub) */
static unsigned long long mul_reads;
static u32 unmapped_first[16]; static int unmapped_n;
static unsigned long long unmapped_count;

static u8 *backing(u32 a, int write)
{
    a &= 0xFFFFFF;
    if (a < 0x100000) return write ? NULL : rom + a;      /* ROM: writes dropped */
    if ((a >> 16) == 0x80) return page80 + (a & 0xFFFF);
    if (a >= 0x900000 && a < 0x930000) return gfx + (a - 0x900000);
    if ((a >> 16) == 0xFF) return wram + (a & 0xFFFF);
    return NULL;
}
static void note_unmapped(u32 a)
{
    unmapped_count++;
    for (int i = 0; i < unmapped_n; i++) if (unmapped_first[i] == a) return;
    if (unmapped_n < 16) unmapped_first[unmapped_n++] = a;
}
/* input stub: active-low, all released (0xFF) unless a pulse is scheduled.
 * Pulse bits are a GUESS at the system port $800018 (coin/start live there on
 * CPS1); labelled stub, verified only by whether behaviour changes. */
static int frame_no;
static int coin_frame = -1, start_frame = -1, pulse_len = 6;
static u8 input_byte(u32 a)
{
    u8 v = 0xFF;
    if (a == 0x800018) {
        if (coin_frame >= 0 && frame_no >= coin_frame && frame_no < coin_frame + pulse_len) v &= ~0x01;
        if (start_frame >= 0 && frame_no >= start_frame && frame_no < start_frame + pulse_len) v &= ~0x10;
    }
    return v;
}
u8 host_rb(u32 a)
{
    a &= 0xFFFFFF; n_read[a >> 16]++;
    if (a >= 0x800000 && a < 0x800020) return input_byte(a);
    if (a == 0x800142) { mul_reads++; return (u8)(((cpsb_146 * cpsb_144) & 0xFFFF) >> 8); }
    if (a == 0x800143) { mul_reads++; return (u8)((cpsb_146 * cpsb_144) & 0xFF); }
    u8 *p = backing(a, 0);
    if (!p) { note_unmapped(a); return 0xFF; }
    return *p;
}
u16 host_rw(u32 a) { return (host_rb(a) << 8) | host_rb(a + 1); }
u32 host_rl(u32 a) { return ((u32)host_rw(a) << 16) | host_rw(a + 2); }
void host_wb(u32 a, u32 v)
{
    a &= 0xFFFFFF; v &= 0xFF; n_write[a >> 16]++;
    if (a == 0x800181) { io_writes_181++; snd_last_181 = v; }
    if (a == 0x800189) { io_writes_189++; snd_last_189 = v; }
    u8 *p = backing(a, 1);
    if (!p) { if (a >= 0x100000) note_unmapped(a); return; }
    *p = v;
}
void host_ww(u32 a, u32 v)
{
    a &= 0xFFFFFF; v &= 0xFFFF;
    if (a == 0x800144) cpsb_144 = v;
    if (a == 0x800146) cpsb_146 = v;
    if (a == 0x80015E) cpsb_15e = v;
    host_wb(a, v >> 8); host_wb(a + 1, v);
}
void host_wl(u32 a, u32 v) { host_ww(a, v >> 16); host_ww(a + 2, v); }
u8 *host_wram(void) { return wram; }
u8 *host_spanw(u32 a, u32 n) { (void)a; (void)n; return NULL; }        /* stub: unused in single-file */
const u8 *host_spanr(u32 a, u32 n) { (void)a; (void)n; return NULL; }  /* stub: unused in single-file */
u32 nat_sw(u32 pc) { fprintf(stderr, "nat_sw stub called pc=%06X\n", pc); return 0; }
void dlog(u32 pc) { (void)pc; }   /* dispatch-entry hook; counting done in tr_hook */

/* ---- execution control via TRACE hook ---- */
#define IDLE_PC_CANDIDATE 0xDC8
static jmp_buf jb;
enum { RUN_IDLE = 1, RUN_BAD, RUN_BUDGET, RUN_WALL };
static u32 bad_pc, resume_pc;
static unsigned long long insns_total, insns_frame, budget_frame = 4000000ULL;
static unsigned long long idle_hits, idle_returns, da8_hits, d9e_hits, dca_hits, irq_handler_hits;
static u8 seen[0x100000];
static u32 first_order[0x100000]; static int first_n;
static u32 ring[64]; static int ring_i;   /* last PCs before a stop */
static struct timespec t_start; static double wall_limit = 120.0;
static const struct { u32 pc; const char *name; } milestones[] = {
    {0x5FE,"reset"},{0x624,"init CPS regs"},{0x7A2,"delay loop"},{0x7A6,"A5=FFFF8000"},
    {0x83C,"jmp B06"},{0xB06,"scheduler setup"},{0xB1C,"SR=2000 (IRQ on)"},{0xB20,"enter scheduler"},
    {0xD9E,"scheduler scan"},{0xDA8,"scan top"},{0xDCA,"task dispatch"},{0xDFC,"task resume (rte)"},
    {0xE12,"task start (user mode)"},{0xF4A,"main task entry"},{0xB24,"IRQ2 handler"},
    {0xC24,"VBlank flag set"},{0xC66,"IRQ rte"},{0x104C,"input decode"},
};
static u8 milestone_seen[sizeof milestones / sizeof milestones[0]];

void tr_hook(u32 pc)
{
    insns_total++; insns_frame++;
    ring[ring_i++ & 63] = pc;
    if (pc < 0x100000 && !seen[pc]) {
        seen[pc] = 1; first_order[first_n++] = pc;
        for (unsigned i = 0; i < sizeof milestones / sizeof milestones[0]; i++)
            if (milestones[i].pc == pc && !milestone_seen[i]) {
                milestone_seen[i] = 1;
                printf("MILESTONE frame=%d insn=%llu pc=%06X %s\n", frame_no, insns_total, pc, milestones[i].name);
            }
    }
    if (pc == 0xDA8) da8_hits++;
    if (pc == 0xD9E) d9e_hits++;
    if (pc == 0xDCA) dca_hits++;
    if (pc == 0xB24) irq_handler_hits++;
    /* M8A: TR(0xDC8) now fires only on resume (dispatch via R_ label, bra
     * $d9e executes), once per frame after boot. The idle return itself
     * (flow entry via L_) does not execute TR, so idle_hits counts resumes;
     * idle_returns (in run_once) counts cpu_run() idle returns incl. boot.
     * No longjmp here any more: cpu_run() returns on its own. */
    if (pc == IDLE_PC_CANDIDATE) idle_hits++;
    if (insns_frame >= budget_frame) { resume_pc = pc; longjmp(jb, RUN_BUDGET); }
    if ((insns_total & 0xFFFFF) == 0) {
        struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
        double el = (now.tv_sec - t_start.tv_sec) + (now.tv_nsec - t_start.tv_nsec) / 1e9;
        if (el > wall_limit) { resume_pc = pc; longjmp(jb, RUN_WALL); }
    }
}
void cpu_bad(u32 pc) { bad_pc = pc; resume_pc = pc; longjmp(jb, RUN_BAD); }

static int run_once(void)
{
    insns_frame = 0;
    int r = setjmp(jb);
    if (r == 0) {
        cpu_run();  /* M8A: returns only at IDLE_PC (cpu_bad longjmps out) */
        resume_pc = C.pc;
        if (C.pc != IDLE_PC_CANDIDATE) { bad_pc = C.pc; return RUN_BAD; }
        idle_returns++;
        return RUN_IDLE;
    }
    C.pc = resume_pc;
    return r;
}

int main(int argc, char **argv)
{
    const char *prg_path = "../work/prg.bin";
    int frames = 600;
    const char *pcs_out = NULL;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--frames") && i + 1 < argc) frames = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--budget") && i + 1 < argc) budget_frame = strtoull(argv[++i], 0, 0);
        else if (!strcmp(argv[i], "--coin") && i + 1 < argc) coin_frame = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--start") && i + 1 < argc) start_frame = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--pcs-out") && i + 1 < argc) pcs_out = argv[++i];
        else if (!strcmp(argv[i], "--wall") && i + 1 < argc) wall_limit = atof(argv[++i]);
        else prg_path = argv[i];
    }
    FILE *f = fopen(prg_path, "rb");
    if (!f) { perror(prg_path); return 2; }
    size_t got = fread(rom, 1, sizeof rom, f); fclose(f);
    printf("prg %s %zu bytes SSP=%08X reset=%08X\n", prg_path, got, host_rl(0), host_rl(4));
    memset(page80, 0xFF, sizeof page80);
    /* WRAM/gfx zero, as WoF master_main does; arcade RAM test rewrites patterns anyway */
    clock_gettime(CLOCK_MONOTONIC, &t_start);

    memset(&C, 0, sizeof C);
    C.s = 1; C.ipl = 7; C.a[7] = host_rl(0); C.ssp = C.a[7]; C.pc = host_rl(4); C.irq = 0;

    int stops[5] = {0};
    frame_no = 0;
    int r = run_once();   /* boot to first idle, no IRQ yet (WoF master_main pattern) */
    stops[r < 5 ? r : 0]++;
    printf("BOOT stop=%d frame_insns=%llu total=%llu unique_pcs=%d resume_pc=%06X ipl=%u s=%u\n",
           r, insns_frame, insns_total, first_n, resume_pc, C.ipl, C.s);
    if (r == RUN_BAD) printf("CPU_BAD pc=%06X\n", bad_pc);

    for (frame_no = 1; frame_no <= frames && r == RUN_IDLE; frame_no++) {
        C.irq = 2;
        r = run_once();
        stops[r < 5 ? r : 0]++;
        if (frame_no % 60 == 0 || r != RUN_IDLE) {
            printf("FRAME %d stop=%d frame_insns=%llu total=%llu unique_pcs=%d resume=%06X "
                   "task_states=", frame_no, r, insns_frame, insns_total, first_n, resume_pc);
            for (int t = 0; t < 16; t++) printf("%02X", wram[0x804C + t * 0x10]);
            printf(" flag814C=%02X stageFFA4C4=%02X snd181=%llu/%02X snd189=%llu/%02X mul=%llu\n",
                   wram[0x814C], wram[0xA4C4], io_writes_181, snd_last_181,
                   io_writes_189, snd_last_189, mul_reads);
        }
        if (r == RUN_BAD) {
            printf("CPU_BAD pc=%06X frame=%d last_pcs:", bad_pc, frame_no);
            for (int k = 0; k < 16; k++) printf(" %06X", ring[(ring_i - 16 + k) & 63]);
            printf("\n");
        }
        if (r == RUN_BUDGET || r == RUN_WALL) {
            printf("STOP %s at pc=%06X frame=%d last_pcs:", r == RUN_BUDGET ? "BUDGET" : "WALL", resume_pc, frame_no);
            for (int k = 0; k < 16; k++) printf(" %06X", ring[(ring_i - 16 + k) & 63]);
            printf("\n");
        }
    }
    struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
    double el = (now.tv_sec - t_start.tv_sec) + (now.tv_nsec - t_start.tv_nsec) / 1e9;
    printf("SUMMARY frames_run=%d stops idle=%d bad=%d budget=%d wall=%d insns=%llu unique_pcs=%d "
           "idle_hits=%llu idle_returns=%llu da8=%llu d9e=%llu dca_dispatch=%llu irq_handler=%llu wall_s=%.2f\n",
           frame_no - 1, stops[RUN_IDLE], stops[RUN_BAD], stops[RUN_BUDGET], stops[RUN_WALL],
           insns_total, first_n, idle_hits, idle_returns, da8_hits, d9e_hits, dca_hits, irq_handler_hits, el);
    printf("IO pages read:");  for (int p = 0; p < 256; p++) if (n_read[p]) printf(" %02X:%llu", p, n_read[p]);
    printf("\nIO pages write:"); for (int p = 0; p < 256; p++) if (n_write[p]) printf(" %02X:%llu", p, n_write[p]);
    printf("\nunmapped_count=%llu first:", unmapped_count);
    for (int i = 0; i < unmapped_n; i++) printf(" %06X", unmapped_first[i]);
    printf("\nCPSA shadow 800100:");
    for (int i = 0; i < 0x40; i += 2) printf(" %02X%02X", page80[0x100 + i], page80[0x101 + i]);
    printf("\nCPSB shadow 800140:");
    for (int i = 0; i < 0x40; i += 2) printf(" %02X%02X", page80[0x140 + i], page80[0x141 + i]);
    printf("\n");
    if (pcs_out) {
        FILE *o = fopen(pcs_out, "w");
        for (int i = 0; i < first_n; i++) fprintf(o, "%06x\n", first_order[i]);
        fclose(o);
        printf("pcs_out %s %d lines (first-visit order)\n", pcs_out, first_n);
    }
    return (stops[RUN_BAD] || stops[RUN_BUDGET] || stops[RUN_WALL]) ? 1 : 0;
}
