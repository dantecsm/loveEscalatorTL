.section .text
.globl stub_start
stub_start:
    pushal
    push %es
    movl %ds, %eax
    movl %eax, %es
    movzwl %di, %eax
    subl $0x500, %eax
    andl $0xFFFF, %eax
    movl $0x500, %ebx
    movl 0x178100, %edi
    movl $0x10000, %edx
    subl %eax, %edx
    cmpl %ebx, %edx
    jbe 1f
    movl %ebx, %edx
1:
    movl %eax, %esi
    addl $0x1800000, %esi
    movl %edx, %ecx
    rep movsb
    subl %edx, %ebx
    jz 2f
    movl $0x1800000, %esi
    movl %ebx, %ecx
    rep movsb
2:
    addl $0x500, 0x178100
    pop %es
    popal
    ret
