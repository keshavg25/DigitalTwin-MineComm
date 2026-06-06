nums = [0,1,0,3,12]
left = 0
right = 1

while left < right :
            if nums[left] == 0:
                nums[left] , nums[right] = nums[right] , nums[left]
                left+=1
            if nums[right] != 0:
                right+=1

print(nums)