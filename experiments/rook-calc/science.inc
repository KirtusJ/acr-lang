/* Native numerical extension. x87 initialized in start.s, no libc. */
typedef long double R;
static const R pi=3.14159265358979323846264338327950288L;
static int degrees;
static const char *failure;
static void fail(const char *why){if(!failure)failure=why;}
static R domain(void){fail("Domain error");return 0;}
static R mag(R x){return x<0?-x:x;}
static int usable(R x){
    return x==0 || (mag(x)>=1e-100L && mag(x)<=1e100L);
}
static R divide(R x,R y){
    if(y==0){fail("Zero divisor");return 0;}
    return x/y;
}
static R root(R x){
    if(!(x>=0))return domain();
    R y;
    __asm__("fsqrt":"=t"(y):"0"(x));
    return y;
}
static R logn(R x){
    if(!(x>0))return domain();
    R y;
    __asm__("fyl2x":"=t"(y):"0"(x),"u"(0.693147180559945309417232121458L):"st(1)");
    return y;
}
static R exponential(R x){
    if(!(mag(x)<=500)){fail("Exponential range");return 0;}
    R t=x*1.442695040888963407359924681L;
    int n=(int)t;
    R y;
    __asm__("f2xm1":"=t"(y):"0"(t-n));
    y+=1;
    while(n>0){y*=2;n--;}
    while(n<0){y/=2;n++;}
    return y;
}
static int whole(R x,int limit){
    if(!(x>=0 && x<=limit) || x!=(int)x){fail("Integer outside allowed range");return 0;}
    return (int)x;
}
static R power(R x,R y){
    if(x==0)return y>0?0:domain();
    if(mag(y)<=10000 && y==(int)y){
        int n=(int)mag(y);
        R result=1;
        if(y<0)x=1/x;
        while(n){
            if(n&1)result*=x;
            n/=2;
            if(n)x*=x;
            if(!(mag(result)>=1e-150L && mag(result)<=1e150L &&
                 mag(x)>=1e-150L && mag(x)<=1e150L)){
                fail("Power range");return 0;
            }
        }
        return result;
    }
    return exponential(y*logn(x));
}
static R nth(R x,R n){
    if(n<=0)return domain();
    if(x<0){
        int k=whole(n,9999);
        if(!(k&1))return domain();
        return -power(-x,1/n);
    }
    return power(x,1/n);
}
static R angle(R x){return degrees?x*(pi/180):x;}
static R units(R x){return degrees?x*(180/pi):x;}
static R sine(R x){
    if(!(mag(x)<=1e6L))return domain();
    R y;
    __asm__("fsin":"=t"(y):"0"(x));
    return y;
}
static R cosine(R x){
    if(!(mag(x)<=1e6L))return domain();
    R y;
    __asm__("fcos":"=t"(y):"0"(x));
    return y;
}
static R trigdiv(R a,R b){return mag(b)<1e-15L?domain():a/b;}
static R phase(R y,R x){
    if(!x&&!y)return domain();
    if(y==0)return x<0?pi:0;
    R z;
    __asm__("fpatan":"=t"(z):"0"(x),"u"(y):"st(1)");
    return z;
}
static R norm(R x,R y){return root(x*x+y*y);}
static R sh(R x){
    if(mag(x)<1e-5L)return x*(1+x*x/6);
    return (exponential(x)-exponential(-x))/2;
}
static R ch(R x){return (exponential(x)+exponential(-x))/2;}
static void polar(R r,R t,R *o){
    if(r<0)fail("Negative radius");
    o[0]=r*cosine(t);o[1]=r*sine(t);
}
static void complex_div(R a,R b,R c,R d,R *o){
    R den=c*c+d*d;
    o[0]=divide(a*c+b*d,den);o[1]=divide(b*c-a*d,den);
}
static void quadratic(R a,R b,R c,R *o){
    if(!a){fail("Leading coefficient zero");return;}
    R disc=b*b-4*a*c;
    if(disc<0){
        o[0]=o[2]=-b/(2*a);
        o[1]=root(-disc)/(2*mag(a));o[3]=-o[1];
    }else{
        R q=-0.5L*(b+(b<0?-root(disc):root(disc)));
        o[0]=q/a;o[2]=q?c/q:0;
    }
}
static R cubic(const R *v,R x){return ((v[0]*x+v[1])*x+v[2])*x+v[3];}
static R deriv(const R *v,R x){return (3*v[0]*x+2*v[1])*x+v[2];}
static R area(const R *v,R x){return (((v[0]/4*x+v[1]/3)*x+v[2]/2)*x+v[3])*x;}
static R choose(int n,int k){
    if(k>n)return domain();
    if(k>n-k)k=n-k;
    R a=1;
    for(int i=1;i<=k;i++)a=a*(n+1-i)/i;
    return a;
}
static R factor(int n,int r){
    if(r>n)return domain();
    R a=1;
    for(int i=0;i<r;i++)a*=n-i;
    return a;
}
static R binom(int n,int k,R p){
    if(k>n||p<0||p>1)return domain();
    if(p==0)return k==0;
    if(p==1)return n==k;
    return choose(n,k)*power(p,k)*power(1-p,n-k);
}
static R normal(R z,int cumulative){
    const R inv=0.39894228040143267794L;
    if(mag(z)>20)return domain();
    if(!cumulative)return inv*exponential(-z*z/2);
    /* Composite Simpson on [abs(z), 24], using symmetry for the upper side. */
    R t=mag(z),step=(24-t)/1024,sum=0;
    for(int i=0;i<=1024;i++){
        R u=t+i*step;
        sum+=(i==0||i==1024?1:i%2?4:2)*exponential(-u*u/2);
    }
    R tail=inv*sum*step/3;
    return z<0?tail:1-tail;
}
static void stats(int id,const R *v,int n,R *o){
    int stride=id>=7?2:1;
    R x[10],sum=0,sy=0;
    for(int i=0;i<n;i++){
        sum+=(x[i]=v[i*stride]);
        if(stride==2)sy+=v[2*i+1];
    }
    R mx=sum/n,my=sy/n,xx=0,yy=0,xy=0,t=0;
    for(int i=0;i<n;i++){
        R dx=x[i]-mx,dy=stride==2?v[2*i+1]-my:0;
        xx+=dx*dx;yy+=dy*dy;xy+=dx*dy;
        if(id==4)t+=x[i]*x[i];
        if(id==5)t+=logn(x[i]);
        if(id==6)t+=divide(1,x[i]);
    }
    for(int i=1;i<n;i++)for(int j=i;j>0 && x[j]<x[j-1];j--){
        R tmp=x[j];x[j]=x[j-1];x[j-1]=tmp;
    }
    switch(id){
    case 0:o[0]=sum;o[1]=mx;o[2]=x[0];o[3]=x[n-1];break;
    case 1:o[0]=(x[n/2]+x[(n-1)/2])/2;o[1]=x[n-1]-x[0];break;
    case 2:case 3:o[0]=xx/(n-(id==3));o[1]=root(o[0]);break;
    case 4:o[0]=root(t/n);break;
    case 5:o[0]=exponential(t/n);break;
    case 6:o[0]=divide(n,t);break;
    case 7:o[0]=divide(xy,xx);o[1]=my-o[0]*mx;break;
    case 8:o[0]=divide(xy,root(xx*yy));break;
    case 9:o[0]=xy/n;break;
    }
}
static void evaluate(int id,const R *v,int n,R *o){
    R a=v[0],b=v[1],c=v[2],d=v[3],e=v[4],f=v[5],g=v[6],h=v[7];
    R t=0,u=0,w=0,r=0;
    int k=0,l=0;
    switch(id){
    case 10:r=a+b;break;
    case 11:r=a-b;break;
    case 12:r=a*b;break;
    case 13:r=divide(a,b);break;
    case 14:r=divide(1,a);break;
    case 15:r=mag(a);break;
    case 16:r=a*b/100;break;
    case 17:r=100*divide(b-a,a);break;
    case 18:r=a*(1+b/100);break;
    case 19:r=divide(a*c,b);break;
    case 20:r=a*a;break;
    case 21:r=root(a);break;
    case 22:r=nth(a,3);break;
    case 23:r=power(a,b);break;
    case 24:r=nth(a,b);break;
    case 25:r=logn(a);break;
    case 26:r=logn(a)/logn(10);break;
    case 27:r=divide(logn(a),logn(b));break;
    case 28:r=exponential(a);break;
    case 29:r=power(10,a);break;
    case 30:r=sine(angle(a));break;
    case 31:r=cosine(angle(a));break;
    case 32:r=trigdiv(sine(angle(a)),cosine(angle(a)));break;
    case 33:r=units(phase(a,root(1-a*a)));break;
    case 34:r=units(phase(root(1-a*a),a));break;
    case 35:r=units(phase(a,1));break;
    case 36:r=units(phase(a,b));break;
    case 37:r=norm(a,b);break;
    case 38:r=a*pi/180;break;
    case 39:r=a*180/pi;break;
    case 40:r=sh(a);break;
    case 41:r=ch(a);break;
    case 42:r=mag(a)>30?(a<0?-1:1):sh(a)/ch(a);break;
    case 43:r=mag(a)<1e-7L?a:(a<0?-1:1)*logn(mag(a)+root(a*a+1));break;
    case 44:r=a<1?domain():logn(a+root(a*a-1));break;
    case 45:r=mag(a)>=1?domain():mag(a)<1e-7L?a:logn((1+a)/(1-a))/2;break;
    case 46:r=trigdiv(1,cosine(angle(a)));break;
    case 47:r=trigdiv(1,sine(angle(a)));break;
    case 48:r=trigdiv(cosine(angle(a)),sine(angle(a)));break;
    case 49:if(a<=0||b<=0)domain();r=norm(a,b);o[1]=units(phase(b,a));break;
    case 50:r=a+c;o[1]=b+d;break;
    case 51:r=a-c;o[1]=b-d;break;
    case 52:r=a*c-b*d;o[1]=a*d+b*c;break;
    case 53:complex_div(a,b,c,d,o);return;
    case 54:r=a;o[1]=-b;break;
    case 55:complex_div(1,0,a,b,o);return;
    case 56:r=norm(a,b);break;
    case 57:r=units(phase(b,a));break;
    case 58:r=norm(a,b);o[1]=units(phase(b,a));break;
    case 59:polar(a,angle(b),o);return;
    case 60:r=a*a-b*b;o[1]=2*a*b;break;
    case 61:
        t=root((norm(a,b)+mag(a))/2);
        if(a>=0){r=t;o[1]=t?b/(2*t):0;}
        else{r=mag(b)/(2*t);o[1]=b<0?-t:t;}
        break;
    case 62:
        if(!a&&!b){if(d||c<=0)domain();break;}
        t=logn(norm(a,b));u=phase(b,a);
        polar(exponential(c*t-d*u),d*t+c*u,o);return;
    case 63:polar(exponential(a),b,o);return;
    case 64:r=logn(norm(a,b));o[1]=phase(b,a);break;
    case 65:r=sine(a)*ch(b);o[1]=cosine(a)*sh(b);break;
    case 66:r=cosine(a)*ch(b);o[1]=-sine(a)*sh(b);break;
    case 67:
        if(!b){r=trigdiv(sine(a),cosine(a));break;}
        complex_div(sine(a)*ch(b),cosine(a)*sh(b),cosine(a)*ch(b),-sine(a)*sh(b),o);return;
    case 68:r=sh(a)*cosine(b);o[1]=ch(a)*sine(b);break;
    case 69:r=ch(a)*cosine(b);o[1]=sh(a)*sine(b);break;
    case 70:r=divide(-b,a);break;
    case 71:quadratic(a,b,c,o);return;
    case 72:r=divide(c*e-b*f,a*e-b*d);o[1]=divide(a*f-c*d,a*e-b*d);break;
    case 73:r=divide(d-b,a-c);o[1]=a*r+b;break;
    case 74:r=divide(d-b,c-a);o[1]=b-r*a;break;
    case 75:r=divide(-b,2*a);o[1]=(a*r+b)*r+c;break;
    case 76:r=b*b-4*a*c;break;
    case 77:r=norm(a-c,b-d);o[1]=(a+c)/2;o[2]=(b+d)/2;break;
    case 78:r=divide(a*b,c);break;
    case 79:r=divide(logn(divide(c,a)),logn(b));break;
    case 80:r=a*d-b*c;break;
    case 81:t=a*d-b*c;r=divide(d,t);o[1]=divide(-b,t);o[2]=divide(-c,t);o[3]=divide(a,t);break;
    case 82:r=a;o[1]=c;o[2]=b;o[3]=d;break;
    case 83:r=a+d;break;
    case 84:case 85:for(int i=0;i<4;i++)o[i]=v[i]+(id==84?1:-1)*v[i+4];return;
    case 86:r=a*e+b*g;o[1]=a*f+b*h;o[2]=c*e+d*g;o[3]=c*f+d*h;break;
    case 87:for(int i=0;i<4;i++)o[i]=v[i]*e;return;
    case 88:r=a*e+b*f;o[1]=c*e+d*f;break;
    case 89:quadratic(1,-(a+d),a*d-b*c,o);return;
    case 90:r=root(a*a+b*b+c*c);break;
    case 91:t=root(a*a+b*b+c*c);for(int i=0;i<3;i++)o[i]=divide(v[i],t);return;
    case 92:case 93:for(int i=0;i<3;i++)o[i]=v[i]+(id==92?1:-1)*v[i+3];return;
    case 94:r=a*d+b*e+c*f;break;
    case 95:r=b*f-c*e;o[1]=c*d-a*f;o[2]=a*e-b*d;break;
    case 96:r=units(phase(root((b*f-c*e)*(b*f-c*e)+(c*d-a*f)*(c*d-a*f)+(a*e-b*d)*(a*e-b*d)),a*d+b*e+c*f));break;
    case 97:t=divide(a*d+b*e+c*f,d*d+e*e+f*f);r=t*d;o[1]=t*e;o[2]=t*f;break;
    case 98:r=a*d;o[1]=b*d;o[2]=c*d;break;
    case 99:r=root((a-d)*(a-d)+(b-e)*(b-e)+(c-f)*(c-f));break;
    case 100 ... 109:stats(id-100,v,n,o);return;
    case 110:k=whole(a,69);r=factor(k,k);break;
    case 111:case 112:k=whole(a,100);l=whole(b,100);r=id==111?factor(k,l):choose(k,l);break;
    case 113:case 114:
        k=whole(a,100);l=whole(b,100);
        if(id==113)r=binom(k,l,c);
        else for(int i=0;i<=l;i++)r+=binom(k,i,c);
        break;
    case 115:case 116:
        if(c<=0){domain();break;}
        r=normal((a-b)/c,id==116);if(id==115)r/=c;break;
    case 117:k=whole(a,100);if(b<0||b>200){domain();break;}
        r=exponential(-b)*(k?power(b,k):1)/factor(k,k);break;
    case 118:if(a<0||b<0)domain();r=divide(a,a+b);break;
    case 119:if(a<0||a>1||b<0||b>1)domain();r=a*b;o[1]=a+b-r;break;
    case 120:r=cubic(v,e);break;
    case 121:r=deriv(v,e);break;
    case 122:r=area(v,f)-area(v,e);break;
    case 123:for(int i=0;i<5;i++)o[i]=cubic(v,e+i*f);return;
    case 124:
        t=cubic(v,e);u=cubic(v,f);
        if(e>=f){domain();break;}
        if(!t){r=e;break;}if(!u){r=f;break;}
        if((t<0)==(u<0)){fail("No sign change");break;}
        for(int i=0;i<128;i++){
            r=(e+f)/2;w=cubic(v,r);
            if(!w||r==e||r==f)break;
            if((w<0)==(t<0))e=r;else f=r;
        }
        if(w && f-e>1e-14L*(1+mag(r)))fail("No convergence");
        break;
    case 125:r=(a*d+b)*d+c;break;
    case 126:r=2*a*d+b;break;
    case 127:r=((a*e/3+b/2)*e+c)*e-((a*d/3+b/2)*d+c)*d;break;
    case 128:r=deriv(v,e);o[1]=cubic(v,e)-e*r;break;
    case 129:r=divide(cubic(v,f)-cubic(v,e),f-e);break;
    case 130:r=a*9/5+32;break;
    case 131:r=(a-32)*5/9;break;
    case 132:r=a+273.15L;break;
    case 133:r=a*0.62137119223733397L;break;
    case 134:r=a*1.609344L;break;
    case 135:r=a/0.45359237L;break;
    case 136:r=a*0.45359237L;break;
    case 137:r=a*2.54L;break;
    case 138:r=a/2.54L;break;
    case 139:r=a*3600;break;
    case 150:r=(a+b)*c;break;
    case 151:r=a+b*c;break;
    case 152:r=divide(a-b,c+d);break;
    case 153:r=power(a+b,c);break;
    case 154:r=divide(a*b+c*d,b+d);break;
    case 155:r=a*power(1+b/100,c);break;
    case 156:case 157:
        k=whole(c,10000);if(!k)domain();
        r=id==156?a+(k-1)*b:a*(k==1?1:power(b,k-1));
        o[1]=id==156?c*(a+r)/2:b==1?a*c:a*(1-power(b,c))/(1-b);break;
    case 158:if(a<0)domain();r=pi*a*a;o[1]=2*pi*a;break;
    case 159:if(a<0)domain();r=4*pi*a*a*a/3;o[1]=4*pi*a*a;break;
    default:fail("Unknown tool");
    }
    o[0]=r;
}
