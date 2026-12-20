extern void __attribute__((ms_abi)) emp_run(void*);
void invoke(void *box){emp_run(box);}
