// SPDX-License-Identifier: GPL-3.0-or-later
#include <vulkan/vulkan.h>
#include <stdio.h>
int main(void){
 VkInstance i;VkApplicationInfo a={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.apiVersion=VK_API_VERSION_1_3};
 VkInstanceCreateInfo c={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&a};
 VkResult r=vkCreateInstance(&c,NULL,&i);printf("vkCreateInstance=%d\n",r);if(r)return 1;
 VkPhysicalDevice d[8];uint32_t n=8;r=vkEnumeratePhysicalDevices(i,&n,d);if(r||!n)return 2;
 for(uint32_t j=0;j<n;j++){
 VkPhysicalDeviceProperties p;vkGetPhysicalDeviceProperties(d[j],&p);
 printf("gpu%u %s vendor=%04x id=%04x devType=%d api=%d.%d.%d\n",j,p.deviceName,p.vendorID,p.deviceID,p.deviceType,VK_API_VERSION_MAJOR(p.apiVersion),VK_API_VERSION_MINOR(p.apiVersion),VK_API_VERSION_PATCH(p.apiVersion));
 VkPhysicalDeviceVulkan12Features ff={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
 VkPhysicalDeviceVulkan13Features f3={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
 VkPhysicalDeviceFeatures2 f={.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,.pNext=&ff};ff.pNext=&f3;
 vkGetPhysicalDeviceFeatures2(d[j],&f);
 printf("BDA=%u indexing=%u runtimeArray=%u timeline=%u dynamicRendering=%u sync2=%u int64=%u geometry=%u fp16=%u drawParameters? multiDrawIndirect=%u\n",ff.bufferDeviceAddress,ff.descriptorIndexing,ff.runtimeDescriptorArray,ff.timelineSemaphore,f3.dynamicRendering,f3.synchronization2,f.features.shaderInt64,f.features.geometryShader,ff.shaderFloat16,f.features.multiDrawIndirect);
 uint32_t m=512;VkExtensionProperties e[512];vkEnumerateDeviceExtensionProperties(d[j],NULL,&m,e);
 for(unsigned k=0;k<m;k++)printf("%s\n",e[k].extensionName);
 }
 vkDestroyInstance(i,NULL);
}
