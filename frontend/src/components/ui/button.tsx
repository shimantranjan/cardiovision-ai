import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import { clsx } from 'clsx'
import { forwardRef, type ButtonHTMLAttributes } from 'react'
import { twMerge } from 'tailwind-merge'

const buttonVariants = cva('button', {
  variants: { variant: { default: 'primary', outline: 'secondary-button' } },
  defaultVariants: { variant: 'default' },
})

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { asChild, className, variant, ...props }, ref,
) {
  const Component = asChild ? Slot : 'button'
  return <Component ref={ref} className={twMerge(clsx(buttonVariants({ variant }), className))} {...props} />
})
