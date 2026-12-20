#include "catalog.inc"
extern const u8 number[],exact[],guide[],sequence[];
enum page { HOME, TOOLS, COUNT, PLAN, FIELD, RESULT };
static enum page page;
static int group,tool,id,total,done,samples,nops;
static u8 ops[8],services[8],buf[32],len;
static unsigned excess;
static R args[20],answer,second,memory;
static const char *const steps[]={"","add","subtract","multiply by","divide by",
                                  "raise to power","take nth root","percent of","hypot with"};
static const int step_ids[]={0,10,11,12,13,23,24,16,37};
enum { WHITE=0x0f00,AQUA=0x0b00,GOLD=0x0e00,GREEN=0x0a00,RED=0x0c00 };
static void color(u16 ink){ink_calc=ink;}
static void nl(void){put('\n');}
static void uintout(u64 v,unsigned base){
    char digits[64];int n=0;
    do{digits[n++]="0123456789ABCDEF"[v%base];v/=base;}while(v);
    while(n)put(digits[--n]);
}
static void dec(u64 v){uintout(v,10);}
static void realout(R x){
    if(!x){put('0');return;}
    if(x<0){put('-');x=-x;}
    int e=0;
    while(x>=10){x/=10;e++;}
    while(x<1){x*=10;e--;}
    u64 m=(u64)(x*100000000000.L+0.5L);
    if(m>=1000000000000ULL){m/=10;e++;}
    char digits[12];
    for(int i=11;i>=0;i--){digits[i]='0'+m%10;m/=10;}
    int last=11;
    while(last && digits[last]=='0')last--;
    int scientific=e>=12||e< -5;
    int point=scientific?0:e;
    if(point<0){text("0.");for(int i=-1;i>point;i--)put('0');}
    for(int i=0;i<=last||i<=point;i++){
        if(i && i==point+1)put('.');
        put(digits[i]);
    }
    if(scientific){put('e');if(e<0){put('-');e=-e;}dec(e);}
}
static void clear(void){
    volatile u16 *vga=(void*)0xb8000;
    for(unsigned i=0;i<2000;i++)vga[i]=0x0720;
    pos=0;
}
static void screen(int on){
    (void)on;clear();
    text("EMPEROR OS   /   ROOK 02    x86-64   PIT + IRQ0   /   native claim + sum\n");
    text("c SCIENTIFIC CALCULATOR    p pause/resume    f fault    r recover    h halt\n");
    text("Hex jobs      00 source   01 sink   02 beacon   03 idle   04 halt\n");
    text("IR JB ER FL MS TX RX HB QM PS\n");
}
static void header(const char *title){
    clear();
    text("   ROOK   /   CALC 02            EMPEROR OS                        ");
    text(degrees?"DEG":"RAD");nl();
    text("   ");text(title);nl();
    text("   A answer   I second   M memory   P pi   E Euler     Esc back\n");
    text("   ---------------------------------------------------------------------\n");
    color(WHITE);
}
static void prompt(void){color(GOLD);text("   > ");color(WHITE);len=excess=0;}
static void notice(const char *s){color(RED);text("   ! ");text(s);nl();prompt();}
static void register_value(R value){
    if(value>=0 && value<18446744073709551616.L && (u64)value==value)
        dec((u64)value);
    else realout(value);
}
static void registers(void){
    color(AQUA);text("   A  ");register_value(answer);text("  I ");register_value(second);
    text("  M ");register_value(memory);nl();color(WHITE);
}
static void home(void){
    page=HOME;header("Choose a two-digit group, then one tool digit");
    for(int i=0;i<8;i++){
        for(int j=i;j<16;j+=8){
            color(AQUA);text("   ");if(j<9)put('0');dec(j+1);text("  ");
            color(WHITE);text(groups[j]);
            if(j<8)while(pos%80<39)put(' ');
        }
        nl();
    }
    color(GOLD);text("\n   17  Build a custom sequence     Choose all steps before any values\n\n");
    registers();
    text("   D angle mode   S save A   L load M   Z clear M   Esc task trace\n");
    prompt();
}
static void menu(void){
    page=TOOLS;header(groups[group-1]);
    for(int i=0;i<10;i++){
        color(AQUA);text("   ");dec(i);text("   ");color(WHITE);
        text(forms[(group-1)*10+i].name);nl();
    }
    text("\n   Select one digit. The input order appears before entry.\n");
    registers();prompt();
}
static int words(const char *s){
    int n=1;while(*s)if(*s++==' ')n++;return n;
}
static void word(const char *s,int i){
    while(i && *s)if(*s++==' ')i--;
    while(*s && *s!=' ')put(*s++);
}
static void label(int i){
    if(group==17){text(i?steps[ops[i-1]]:"Start");return;}
    if(group==11){
        if(tool>=7){put(i%2?'y':'x');dec(1+i/2);}
        else{put('x');dec(i+1);}
        return;
    }
    word(forms[id].args,i);
}
static void ask(void){
    color(AQUA);text("   ");dec(done+1);put('/');dec(total);
    text("   ");label(done);prompt();
}
static int route(void){
    u8 state[]={(u8)group,(u8)tool,(u8)total,(u8)done};
    if(call(guide,GUIDE_SIZE,state,4,128)||box.length!=1||
       box.result!=(u64)((group-1)*10+tool)||box.out[0]!=(done==total?0:done+1)){
        home();notice("Guide rejected");return 0;
    }
    id=box.result;
    return 1;
}
static void begin(void){
    done=0;
    for(int i=0;i<20;i++)args[i]=0;
    if(!route())return;
    page=FIELD;
    header(group==17?"Custom sequence   /   evaluate from left to right":forms[id].name);
    color(AQUA);
    if(group==17){
        text("   Start with a value. Then, in order\n");
        for(int i=0;i<nops;i++){text("   ");dec(i+1);text("  ");text(steps[ops[i]]);text("  value ");dec(i+2);nl();}
    }else if(group==11){
        text("   Enter ");dec(samples);text(tool>=7?" pairs in order  x1 y1 x2 y2 ...":" values in order  x1 x2 ...");nl();
    }else{
        text("   Input order    ");text(forms[id].args);nl();
        if(group==9)text("   Row order    [ a b / c d ]    [ e f / g h ]\n");
        if(group==6)text("   z = ReZ + ImZ i    w = ReW + ImW i\n");
        if(group==7)text("   Complex analytic functions always use radians.\n");
        if(group==1)text("   Whole numbers from 0 to 18446744073709551615\n");
        if(group==12)text("   Counts 0..100 (factorial 0..69)   probabilities 0..1\n");
    }
    color(WHITE);text("   Enter one number at a time. B goes back. No spaces or operators.\n\n");
    ask();
}
/* An Emperor number reply contains a scalar magnitude plus sign and scale. */
static int decode(R *x){
    if(len==1){
        switch(buf[0]){
        case 'a':*x=answer;return 1;
        case 'i':*x=second;return 1;
        case 'm':*x=memory;return 1;
        case 'p':*x=pi;return 1;
        case 'e':*x=exponential(1);return 1;
        }
    }
    u8 field[33];field[0]=len;
    for(int i=0;i<32;i++)field[i+1]=buf[i];
    u32 err=call(number,NUMBER_SIZE,field,33,4096);
    if(err){notice(err==33?"Magnitude too large":"Invalid numeric field");return 0;}
    if(box.length!=2||box.out[0]>1||box.out[1]>len){notice("Bad number reply");return 0;}
    *x=(R)box.result;
    for(int i=0;i<box.out[1];i++)*x/=10;
    if(box.out[0])*x=-*x;
    return 1;
}
static int valid_digits(u64 value,const u8 *digits){
    for(int i=19;i>=0;i--){
        if(digits[i]!=(u8)('0'+value%10))return 0;
        value/=10;
    }
    return !value;
}
static u64 exact_call(int op,u64 x,u64 y){
    u8 data[17];data[0]=op;
    for(int i=0;i<8;i++){data[i+1]=x>>(8*i);data[i+9]=y>>(8*i);}
    u32 err=call(exact,EXACT_SIZE,data,17,4096);
    if(op==0){
        u32 status=native_sum(x,y,0,&sum_word);
        if(status!=err || (!status && sum_word!=box.result)){
            fail("Native sum mismatch");return 0;
        }
    }
    if(err){fail(err==34?"Zero divisor":"Integer range");return 0;}
    if(box.length!=20 || !valid_digits(box.result,box.out)){
        fail("Bad digit reply");return 0;
    }
    return box.result;
}
static u32 word32(R x){
    if(!(x>=0 && x<=4294967295.L) || (u32)x!=x){fail("Expected uint32");return 0;}
    return (u32)x;
}
static void bases(R *o){
    if(tool==3 || tool==4){
        int base=tool==3?2:8;
        /* Parse the digit string itself, so all 32 binary digits fit. */
        u64 value=0;
        for(int i=0;i<len;i++){
            if(buf[i]<'0'||buf[i]>='0'+base){fail("Invalid base digit");return;}
            value=value*base+buf[i]-'0';
            if(value>4294967295ULL){fail("Base range");return;}
        }
        o[0]=value;return;
    }
    u32 x=word32(args[0]),y=word32(args[1]);
    if(tool<3)o[0]=x;
    if(tool==5)o[0]=~x;
    if(tool==6||tool==7){
        if(y>=32){fail("Shift count 0..31");return;}
        o[0]=tool==6?x<<y:x>>y;
    }
    if(tool>=8){
        if(!y){fail("Zero divisor");return;}
        int i=0;
        if(tool==9){o[i++]=x/y;x%=y;}
        u64 g=exact_call(5,x,y);
        if(!g){fail("Invalid GCD");return;}
        o[i++]=x/g;o[i]=y/g;
    }
}
static void finish(void){
    R out[5]={0};
    const char *names=group==17?"Result":forms[id].out;
    int count=words(names);
    failure=0;
    if(group==1)out[0]=exact_call(tool,(u64)args[0],(u64)args[1]);
    else if(group==15)bases(out);
    else if(group==17){
        R pair[20]={0};out[0]=args[0];
        for(int i=0;i<nops && !failure;i++){
            pair[0]=out[0];pair[1]=args[i+1];
            evaluate(services[i],pair,0,out);
            if(!usable(out[0]))fail("Step range");
        }
    }else evaluate(id,args,samples,out);
    for(int i=0;i<count;i++)if(!usable(out[i]))fail("Result outside display range");
    if(failure){
        color(RED);text("   ! ");text(failure);text("    Answer unchanged\n");
    }else{
        answer=out[0];second=count>1?out[1]:0;
        color(GREEN);
        for(int i=0;i<count;i++){
            text("   ");word(names,i);text(" = ");
            if(group==1)dec((u64)answer);
            else if(group==15&&tool<3)uintout((u64)answer,tool==0?2:tool==1?8:16);
            else realout(out[i]);
            nl();
        }
    }
    page=RESULT;color(AQUA);text("\n   R repeat    H home    S save first value    Esc tools\n");prompt();
}
static void choose_tool(void){
    if(group==17){
        header("Sequence builder   /   choose up to eight steps, then Enter");
        for(int i=1;i<=8;i++){text("   ");dec(i);text("   ");text(steps[i]);nl();}
        text("\n   Example   13 means add, then multiply. Enter numbers later.\n");
        page=PLAN;prompt();return;
    }
    if(group==11){
        header(forms[id].name);text("   Number of samples or pairs (2 through 10)\n");
        page=COUNT;prompt();return;
    }
    total=words(forms[id].args);begin();
}
static void submit(void){
    if(excess){notice("Field too long");return;}
    if(page==PLAN){
        if(len>8){notice("Use 1 to 8 steps");return;}
        u8 plan[9]={len};
        for(int i=0;i<len;i++)plan[i+1]=buf[i];
        if(call(sequence,SEQUENCE_SIZE,plan,9,512)||box.result!=len||box.length!=8){
            notice("Use step IDs 1..8");return;
        }
        for(int i=0;i<len;i++){
            ops[i]=buf[i]-'0';
            if(ops[i]<1 || ops[i]>8 || box.out[i]!=step_ids[ops[i]]){
                notice("Bad plan reply");return;
            }
            services[i]=box.out[i];
        }
        nops=len;total=nops+1;begin();return;
    }
    if(page==COUNT){
        if(len==2 && buf[0]=='1' && buf[1]=='0')samples=10;
        else if(len==1 && buf[0]>='2' && buf[0]<='9')samples=buf[0]-'0';
        else {notice("Enter 2 through 10");return;}
        total=samples*(tool>=7?2:1);begin();return;
    }
    if(page!=FIELD)return;
    R x=0;
    if(!(group==15 && (tool==3||tool==4)) && !decode(&x))return;
    if(group==1 && (!(x>=0&&x<18446744073709551616.L)||(u64)x!=x)){
        notice("Expected uint64");return;
    }
    args[done++]=x;
    if(!route())return;
    if(!box.out[0])finish();else ask();
}
/* -1 means FIFO empty. Zero means a consumed and ignored event. */
static int scan(u8 sc){
    static u8 ext,skip,shift;
    static const char keys[128]={
        [1]=27,[2]='1',[3]='2',[4]='3',[5]='4',[6]='5',[7]='6',[8]='7',
        [9]='8',[10]='9',[11]='0',[12]='-',[14]=8,[28]=13,[52]='.',
        [0x19]='p',[0x21]='f',[0x13]='r',[0x23]='h',[0x2e]='c',[0x1e]='a',
        [0x32]='m',[0x12]='e',[0x17]='i',[0x20]='d',[0x1f]='s',[0x26]='l',
        [0x2c]='z',[0x30]='b',[0x39]=' ',[0x47]='7',[0x48]='8',[0x49]='9',
        [0x4a]='-',[0x4b]='4',[0x4c]='5',[0x4d]='6',[0x4f]='1',[0x50]='2',
        [0x51]='3',[0x52]='0',[0x53]='.'
    };
    if(skip){skip--;return 0;}
    if(sc==0xe1){ext=0;skip=5;return 0;}
    if(sc==0xe0){ext=1;return 0;}
    if(ext){ext=0;return sc==28?13:0;}
    if((sc&127)==42||(sc&127)==54){
        u8 bit=(sc&127)==42?1:2;
        shift=(sc&128)?shift&~bit:shift|bit;
        return 0;
    }
    if(sc&128||sc==29||sc==56||sc==58||sc==69)return 0;
    if(shift && sc>=2 && sc<=13)return '?';
    return keys[sc]?keys[sc]:'?';
}
static int key(void){
    if(get(0x3fd)&1)return get(0x3f8);
    if((get(0x64)&0x21)==1)return scan(get(0x60));
    return -1;
}
static u8 console(void){
    for(int i=0;i<64;i++){
        int c=key();
        if(c<0)return 0;
        if(!c)continue;
        if(c>='A'&&c<='Z')c+=32;
        if(!active){
            if(c!='c')return c;
            active=1;home();return 0;
        }
        if(c==27){
            if(page==HOME){active=0;screen(0);}
            else if(page==TOOLS||group==17)home();
            else menu();
            return 0;
        }
        if(c==8||c==127){
            if(excess){
                if(!--excess){put(8);put(' ');put(8);}
            }
            else if(len){len--;put(8);put(' ');put(8);}
            continue;
        }
        if(c==13||c==10){
            if(!len || page==HOME)continue;
            nl();submit();return 0;
        }
        if(page==RESULT){
            if(c=='h')home();
            else if(c=='r')begin();
            else if(c=='s'){memory=answer;text("Saved\n");prompt();}
            continue;
        }
        if(page==HOME){
            if(!len){
                if(c=='d'){degrees=!degrees;home();continue;}
                if(c=='s'||c=='l'||c=='z'){
                    if(c=='s')memory=answer;
                    if(c=='l'){answer=memory;second=0;}
                    if(c=='z')memory=0;
                    home();continue;
                }
            }
            if(c<'0'||c>'9'){home();continue;}
            if(!len){buf[len++]=c;put(c);continue;}
            group=(buf[0]-'0')*10+c-'0';
            if(group==17){tool=0;choose_tool();}
            else if(group>=1&&group<=16)menu();
            else home();
            continue;
        }
        if(page==TOOLS){
            if(c>='0' && c<='9'){
                tool=c-'0';id=(group-1)*10+tool;choose_tool();
            }
            continue;
        }
        if(page==FIELD && c=='b' && done && !len){nl();done--;ask();continue;}
        if(len==32){
            if(!excess){color(RED);put('!');color(WHITE);}
            if(excess<0xffffffffU)excess++;
            continue;
        }
        if(c<32||c>126)c='?';
        buf[len++]=c;put(c);
    }
    return 0;
}
