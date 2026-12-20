/* Rook: single CPU, one bounded invocation at a time. No libc or BIOS calls. */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
extern void __attribute__((ms_abi)) emp_run(void *);
extern void irq0(void);
extern const u8 policy[],source[],sink[],beacon[];
static const u8 *const jobs[]={source,sink,beacon};
volatile u32 ticks;
struct gate {
    u16 low, selector, flags, middle;
    u32 high, reserved;
};
_Static_assert(sizeof(struct gate)==16, "interrupt gate");
static struct gate idt[256] __attribute__((aligned(16)));

/* Relative to the base supplied in RCX. No typed overlays on byte arrays. */
struct mailbox {
    u32 status, offset, steps, length;
    u64 result;
    u32 bound, reserved;
    u8 out[256], gap[208];
    u32 size, count, budget, unused;
    u8 input[256], pad[256], image[8208], tail[1008], work[6144];
};
#define CHECK(field, n) _Static_assert(__builtin_offsetof(struct mailbox, field)==n, #field)
CHECK(status,0); CHECK(length,12); CHECK(result,16); CHECK(out,32);
CHECK(size,496); CHECK(count,500); CHECK(budget,504); CHECK(input,512);
CHECK(image,1024); CHECK(work,10240);
_Static_assert(sizeof(struct mailbox)==16384, "mailbox size");
static struct mailbox box __attribute__((aligned(16)));
static volatile u8 job_entries;

/* The pointer and length checked at boot name the linked entry itself. */
extern u32 __attribute__((ms_abi)) emx_check(const u8 *,u32);
extern u32 __attribute__((ms_abi)) emx_check_shared(const u8 *,u32);
extern u32 __attribute__((ms_abi)) native_claim(u64,u64,u64,u64 *);
extern u32 __attribute__((ms_abi)) native_sum(u64,u64,u64,u64 *);
static u64 occupied __attribute__((aligned(8)));
static u64 sum_word __attribute__((aligned(8)));

static inline void send(u16 p,u8 v){__asm__ volatile("outb %0,%1"::"a"(v),"Nd"(p));}
static inline u8 get(u16 p){u8 v;__asm__ volatile("inb %1,%0":"=a"(v):"Nd"(p));return v;}
static void setup(void){
    send(0x3f9,0);send(0x3fb,128);send(0x3f8,1);send(0x3f9,0);
    send(0x3fb,3);send(0x3fa,7);send(0x3fc,3);
    /* Only the timer gate is present. No support for recovering CPU exceptions. */
    u64 target=(u64)irq0;
    idt[32]=(struct gate){target,8,0x8e00,target>>16,target>>32,0};
    struct __attribute__((packed)){u16 limit;u64 base;} desc={sizeof idt-1,(u64)idt};
    __asm__ volatile("lidt %0"::"m"(desc):"memory");
    send(0x20,17);send(0xa0,17);send(0x21,32);send(0xa1,40);
    send(0x21,4);send(0xa1,2);send(0x21,1);send(0xa1,1);
    send(0xa1,255);
#ifdef MASK_TIMER
    send(0x21,255);
#else
    send(0x21,254);
#endif
    send(0x43,0x36);send(0x40,0);send(0x40,0); /* PIT divisor 65536 */
}
static unsigned pos;
#ifdef SCIENTIFIC
static u8 active;
static u16 ink_calc;
#endif
static void put(u8 c){
#ifdef SCIENTIFIC
    if(c==8 && !pos)return;
    if(pos%80==79 && c!=8 && c!=10)put(10);
#endif
    volatile u16 *vga=(void*)0xb8000;
    for(unsigned i=0;i<65536 && !(get(0x3fd)&32);i++){}
    send(0x3f8,c);
#ifdef SCIENTIFIC
    if(c==8){pos--;return;}
#endif
    if(c=='\n'){
        pos=(pos/80+1)*80;
        if(pos>=2000){
            for(unsigned i=320;i<1920;i++)vga[i]=vga[i+80];
            pos=1920;
        }
        for(unsigned i=0;i<80;i++)vga[pos+i]=0x0720;
    }else {u16 ink=pos<80?0x1f00:pos<160?0x0f00:pos<240?0x0700:pos<320?0x1b00:0x0a00;
#ifdef SCIENTIFIC
        if(active && pos>=320)ink=ink_calc;
#endif
        vga[pos]=ink|c;pos++;}
}
static void text(const char *s){while(*s)put(*s++);}
static void hex(u8 x){
    const char *digits="0123456789ABCDEF";
    put(digits[x>>4]);put(digits[x&15]);put(' ');
}
static u32 call(const u8 *p,u32 size,const u8 *input,u32 n,u32 budget){
    box.size=size;
    box.count=n;
    box.budget=budget;
    for(u32 i=0;i<n;i++)box.input[i]=input[i];
    for(u32 i=0;i<size;i++)box.image[i]=p[i];
    /* Called only after STI in the main loop. Never invoke the engine from IRQ0. */
    __asm__ volatile("cli":::"memory");
    emp_run(&box);
    __asm__ volatile("sti":::"memory");
    if(box.status){
#ifdef TEST_DIRTY_OUTPUT
        box.out[255]=1; /* Synthetic post-return fault, only in the control build. */
#endif
        u64 dirty=box.length | box.result;
        for(unsigned i=0;i<sizeof box.out;i++)dirty|=box.out[i];
        if(dirty){
            text("LEAK STOP ");
            hex(box.status);
            put('\n');
            for(;;)__asm__ volatile("cli; hlt");
        }
    }
    return box.status;
}

/* Derive the minimum admissible state from the input, not from policy output. */
static int admissible(const u8 *s,u8 job){
    u8 pause=s[3]^(s[6]=='p');
    u8 mask=s[6]=='r'?0:s[4];
    if(s[5])mask|=1u<<(s[5]-1);
    if(box.out[0]>=3 || box.out[1]!=s[1] || box.out[2]>3 ||
       box.out[3]!=pause || box.out[4]!=mask)return 0;
    if((job==4)!=(s[6]=='h'))return 0;
    if(job>=3)return 1;
    if(pause || (mask&(1u<<job)))return 0;
    return job==2 ? s[2]<=1 : job==s[1];
}
#ifdef SCIENTIFIC
#include "science.inc"
#include "console.inc"
#else
static void screen(int on){
    (void)on;
    text("EMPEROR OS   /   ROOK 02    x86-64   PIT + IRQ0   /   native claim + sum\n");
    text("COM1 / PS2    p pause/resume   f starve source   r recover   h halt\n");
    text("Hex jobs      00 source   01 sink   02 beacon   03 idle   04 halt\n");
    text("IR JB ER FL MS TX RX HB QM PS\n");
}
static u8 console(void){
    if(get(0x3fd)&1)return get(0x3f8);
    /* BIOS-configured, translated PS/2 set 1. Ignore releases. */
    if((get(0x64)&0x21)==1){
        switch(get(0x60)){
        case 0x19:return 'p';
        case 0x21:return 'f';
        case 0x13:return 'r';
        case 0x23:return 'h';
        }
    }
    return 0;
}
#endif

void kernel(void){
    setup();
    if(emx_check_shared((const u8 *)native_claim,CLAIM_SIZE) ||
       emx_check((const u8 *)native_sum,SUM_SIZE)){
        text("NATIVE CHECK STOP\n");return;
    }
#ifdef SCIENTIFIC
    degrees=1;
    send(0x3d4,10);send(0x3d5,32);
    ink_calc=0x0f00;
#endif
    screen(0);
    u8 s[7]={0},priv[3]={0},msg=0,fault=0;
    const unsigned sizes[]={SOURCE_SIZE,SINK_SIZE,BEACON_SIZE};
    u32 last=0;
    for(;;){
        /* Atomically wait for a fresh IRQ. Ticks during work can coalesce. */
        __asm__ volatile("cli":::"memory");
        while(ticks==last)__asm__ volatile("sti; hlt; cli":::"memory");
        last=ticks;
        __asm__ volatile("sti":::"memory");
        s[6]=console();
        if(s[6]=='f')fault=1;
        if(s[6]=='r')fault=0;
        u32 err=call(policy,POLICY_SIZE,s,7,139);
        if(err || box.length!=5 || box.result>4){
            text("POLICY STOP ");hex(err);put('\n');return;
        }
        u8 j=box.result;
        if(!admissible(s,j)){
            text("CONTRACT STOP entries ");
            hex(job_entries);
            put('\n');
            return;
        }
        for(unsigned i=0;i<5;i++)s[i]=box.out[i];
        s[5]=0;
        if(j<3){
            u8 input[]={priv[j],j==1?msg:0};
            job_entries++;
            err=call(jobs[j],sizes[j],input,2,(!j && fault)?8:9);
            if(!j)fault=0;
            if(err){
                s[5]=j+1;
            }else{
                if(box.length!=1 || box.result!=box.out[0]){text("JOB STOP\n");return;}
                /* Check the Core increment independently before any commit. */
                if(j!=1 && (native_sum(priv[j],1,0,&sum_word) || (u8)sum_word!=box.result)){
                    text("NATIVE SUM STOP\n");return;
                }
                /* One dispatcher owns the message. No IRQ consumes it. */
                if(!j){
#ifdef TEST_FULL_CHANNEL
                    __atomic_store_n(&occupied,1,__ATOMIC_RELAXED);
#endif
                    u32 status=native_claim(1,1,0,&occupied);
                    if(status){
                        text("CLAIM STOP ");hex(status);put('\n');return;
                    }
                    msg=box.out[0];
                }else if(j==1){
                    msg=0;
                    __atomic_store_n(&occupied,0,__ATOMIC_RELAXED);
                }
                priv[j]=box.out[0];
                s[1]=__atomic_load_n(&occupied,__ATOMIC_RELAXED);
            }
        }
#ifdef SCIENTIFIC
        if(active)continue;
#endif
        hex(last);hex(j);hex(err);hex(s[1]);hex(msg);
        for(unsigned i=0;i<3;i++)hex(priv[i]);
        hex(s[4]);hex(s[3]);put('\n');
        if(j==4){text("HALTED\n");return;}
    }
}
